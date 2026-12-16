"use client";

import { LoaderCircle, Search, Sparkles, X } from "lucide-react";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  listFacilities,
  suggestSearch,
  type FacilityListResponse,
  type SearchIntentOut,
  type SearchSuggestion,
} from "@/lib/api";
import { queryString } from "@/lib/api/query";

export type DirectoryFilterParams = Record<string, string | undefined>;

// Typing pauses shorter than this never reach the API. A full query usually
// takes longer than one keystroke interval, so this removes the burst of
// cancelled suggestion requests without making the list feel late.
const SUGGEST_DEBOUNCE_MS = 140;
const SUGGEST_CACHE_LIMIT = 40;

type DirectorySearchValue = {
  query: string;
  input: string;
  activeParams: DirectoryFilterParams;
  result: FacilityListResponse | null;
  error: string | null;
  isSearching: boolean;
  didYouMean: string | null;
  appliedIntent: SearchIntentOut[];
  suggestedIntent: SearchIntentOut[];
  suggestions: SearchSuggestion[];
  clearSuggestions: () => void;
  setInput: (value: string) => void;
  submit: () => void;
  applyFilters: (overrides: DirectoryFilterParams) => void;
  resetFilters: () => void;
  applySuggestedQuery: (value: string) => void;
  removeIntent: (intent: SearchIntentOut) => void;
  chooseSuggestion: (suggestion: SearchSuggestion) => void;
};

const DirectorySearchContext = createContext<DirectorySearchValue | null>(null);

export function useDirectorySearch() {
  const value = useContext(DirectorySearchContext);
  if (!value) {
    throw new Error("useDirectorySearch must be used inside DirectorySearchProvider");
  }
  return value;
}

export function DirectorySearchProvider({
  initialQuery,
  initialResult,
  initialError,
  filterParams,
  children,
}: {
  initialQuery: string;
  initialResult: FacilityListResponse | null;
  initialError: string | null;
  filterParams: DirectoryFilterParams;
  children: ReactNode;
}) {
  const [input, setInputValue] = useState(initialQuery);
  const [query, setQuery] = useState(initialQuery);
  const [result, setResult] = useState<FacilityListResponse | null>(initialResult);
  const [error, setError] = useState<string | null>(initialError);
  const [isSearching, setIsSearching] = useState(false);
  const [didYouMean, setDidYouMean] = useState<string | null>(initialResult?.did_you_mean ?? null);
  const [appliedIntent, setAppliedIntent] = useState<SearchIntentOut[]>(
    initialResult?.applied_intent ?? [],
  );
  const [suggestedIntent, setSuggestedIntent] = useState<SearchIntentOut[]>(
    initialResult?.suggested_intent ?? [],
  );
  const [suggestions, setSuggestions] = useState<SearchSuggestion[]>([]);
  // Filters now apply in place, so the active set lives in context state and
  // is passed to every later search. A full reload re-seeds it from the URL.
  const [params, setParams] = useState(filterParams);

  const controllerRef = useRef<AbortController | null>(null);
  const suggestControllerRef = useRef<AbortController | null>(null);
  const suggestTimerRef = useRef<number | null>(null);
  const suggestCacheRef = useRef(new Map<string, SearchSuggestion[]>());
  const suggestInFlightRef = useRef<string | null>(null);
  const committedRef = useRef(initialQuery);
  const inFlightRef = useRef<string | null>(null);

  const clearSuggest = useCallback(() => {
    if (suggestTimerRef.current != null) {
      window.clearTimeout(suggestTimerRef.current);
      suggestTimerRef.current = null;
    }
    suggestControllerRef.current?.abort();
    suggestControllerRef.current = null;
    suggestInFlightRef.current = null;
    setSuggestions([]);
  }, []);

  const runSuggest = useCallback((value: string) => {
    if (suggestTimerRef.current != null) {
      window.clearTimeout(suggestTimerRef.current);
      suggestTimerRef.current = null;
    }
    suggestControllerRef.current?.abort();
    suggestControllerRef.current = null;
    suggestInFlightRef.current = null;
    const next = value.trim();
    if (!next) {
      setSuggestions([]);
      return;
    }
    const cached = suggestCacheRef.current.get(next);
    if (cached) {
      setSuggestions(cached);
      return;
    }
    suggestTimerRef.current = window.setTimeout(() => {
      suggestTimerRef.current = null;
      // A submit or filter change may have moved on while the timer waited.
      if (suggestInFlightRef.current === next) return;
      const controller = new AbortController();
      suggestControllerRef.current = controller;
      suggestInFlightRef.current = next;
      suggestSearch(next, 6, { signal: controller.signal })
        .then((data) => {
          if (controller.signal.aborted) return;
          const items = data.suggestions ?? [];
          const cache = suggestCacheRef.current;
          cache.set(next, items);
          while (cache.size > SUGGEST_CACHE_LIMIT) {
            const oldest = cache.keys().next().value;
            if (oldest == null) break;
            cache.delete(oldest);
          }
          setSuggestions(items);
        })
        .catch(() => {
          if (!controller.signal.aborted) setSuggestions([]);
        })
        .finally(() => {
          if (suggestControllerRef.current === controller) {
            suggestControllerRef.current = null;
            suggestInFlightRef.current = null;
          }
        });
    }, SUGGEST_DEBOUNCE_MS);
  }, []);

  const runSearch = useCallback(
    (value: string, override: DirectoryFilterParams = {}) => {
      const next = value.trim();
      const requestParams = { ...params, ...override };
      const hasOverride = Object.keys(override).length > 0;
      if (!hasOverride && next === committedRef.current) {
        // Returning to the committed query cancels a slower search in flight.
        controllerRef.current?.abort();
        controllerRef.current = null;
        inFlightRef.current = null;
        setError(null);
        setIsSearching(false);
        return;
      }
      // A filter change reuses the query but is still a fresh request.
      if (!hasOverride && next === inFlightRef.current) return;

      controllerRef.current?.abort();
      const controller = new AbortController();
      controllerRef.current = controller;
      inFlightRef.current = next;
      setError(null);
      setIsSearching(true);

      listFacilities(
        {
          ...requestParams,
          q: next || undefined,
          sort: next ? "relevance" : undefined,
          limit: 20,
        },
        { signal: controller.signal },
      )
        .then((data) => {
          if (controller.signal.aborted) return;
          setResult(data);
          setDidYouMean(data.did_you_mean ?? null);
          setAppliedIntent(data.applied_intent ?? []);
          setSuggestedIntent(data.suggested_intent ?? []);
          setError(null);
          committedRef.current = next;
          setQuery(next);
          // Keep the URL shareable without asking Next.js to navigate.
          // Preserve the deployed basePath (for example /facilities/directory)
          // so the updated URL remains shareable and reloadable.
          window.history.replaceState(
            null,
            "",
            `${window.location.pathname}${queryString({
              ...requestParams,
              q: next || undefined,
              sort: next ? "relevance" : undefined,
            })}`,
          );
        })
        .catch((caught: unknown) => {
          if (controller.signal.aborted) return;
          setError(
            caught instanceof Error ? caught.message : "The search could not be completed.",
          );
        })
        .finally(() => {
          if (controllerRef.current !== controller) return;
          inFlightRef.current = null;
          setIsSearching(false);
        });
    },
    [params],
  );

  // The URL is shareable from the moment a search is submitted, even while the
  // API request is still running. Preserve the deployed basePath by syncing the
  // current pathname instead of hardcoding /directory.
  const syncUrl = useCallback(
    (value: string, override: DirectoryFilterParams = {}) => {
      const next = value.trim();
      window.history.replaceState(
        null,
        "",
        `${window.location.pathname}${queryString({
          ...params,
          ...override,
          q: next || undefined,
          sort: next ? "relevance" : undefined,
        })}`,
      );
    },
    [params],
  );

  // Typing only updates the controlled value and the suggestion listbox. The
  // directory search runs when the user submits the form (button or Enter), so
  // half-typed queries never replace the results under the cursor.
  const setInput = useCallback(
    (value: string) => {
      setInputValue(value);
      runSuggest(value);
    },
    [runSuggest],
  );

  const submit = useCallback(() => {
    const next = input.trim();
    setQuery(next);
    syncUrl(next);
    clearSuggest();
    runSearch(input);
  }, [clearSuggest, input, runSearch, syncUrl]);

  // Filters apply through the same in-place request path as search, so the
  // query is never dropped and no navigation/refresh is involved.
  const applyFilters = useCallback(
    (overrides: DirectoryFilterParams) => {
      const nextQuery = input.trim();
      const nextParams = { ...params, ...overrides, q: nextQuery || undefined };
      setParams(nextParams);
      setQuery(nextQuery);
      syncUrl(nextQuery, nextParams);
      clearSuggest();
      runSearch(nextQuery, nextParams);
    },
    [clearSuggest, input, params, runSearch, syncUrl],
  );

  const resetFilters = useCallback(() => {
    const cleared: DirectoryFilterParams = { sort: "updated" };
    for (const key of Object.keys(params)) cleared[key] = undefined;
    cleared.sort = "updated";
    setInputValue("");
    setParams(cleared);
    setQuery("");
    syncUrl("", cleared);
    clearSuggest();
    runSearch("", cleared);
  }, [clearSuggest, params, runSearch, syncUrl]);

  const applySuggestedQuery = useCallback(
    (value: string) => {
      setInputValue(value);
      setQuery(value.trim());
      syncUrl(value);
      clearSuggest();
      runSearch(value, { ignore_intent: undefined });
    },
    [clearSuggest, runSearch, syncUrl],
  );

  const removeIntent = useCallback(
    (intent: SearchIntentOut) => {
      const field = params.ignore_intent
        ? [params.ignore_intent, intent.field].join(",")
        : intent.field;
      syncUrl(input, { ignore_intent: field });
      runSearch(input, { ignore_intent: field });
    },
    [input, params.ignore_intent, runSearch, syncUrl],
  );

  const chooseSuggestion = useCallback(
    (suggestion: SearchSuggestion) => {
      applySuggestedQuery(suggestion.label);
    },
    [applySuggestedQuery],
  );

  useEffect(
    () => () => {
      controllerRef.current?.abort();
      if (suggestTimerRef.current != null) {
        window.clearTimeout(suggestTimerRef.current);
      }
      suggestControllerRef.current?.abort();
    },
    [],
  );

  return (
    <DirectorySearchContext.Provider
      value={{
        query,
        input,
        activeParams: params,
        result,
        error,
        isSearching,
        didYouMean,
        appliedIntent,
        suggestedIntent,
        suggestions,
        clearSuggestions: () => setSuggestions([]),
        setInput,
        submit,
        applyFilters,
        resetFilters,
        applySuggestedQuery,
        removeIntent,
        chooseSuggestion,
      }}
    >
      {children}
    </DirectorySearchContext.Provider>
  );
}

export function DirectorySearchBar() {
  const { input, setInput, submit, suggestions, clearSuggestions, chooseSuggestion, isSearching } =
    useDirectorySearch();
  const inputRef = useRef<HTMLInputElement>(null);
  // Keep the active row tied to the exact suggestion list it belongs to, so a
  // refreshed list resets the selection without a setState-in-effect render.
  const [active, setActive] = useState<{ list: SearchSuggestion[]; index: number }>({
    list: [],
    index: -1,
  });
  const activeIndex = active.list === suggestions ? active.index : -1;

  const selectSuggestion = (suggestion: SearchSuggestion) => {
    setActive({ list: [], index: -1 });
    chooseSuggestion(suggestion);
    // Returning focus to the combobox keeps keyboard users in the search flow.
    inputRef.current?.focus();
  };

  return (
    <form
      role="search"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
      className=""
    >
      <label htmlFor="site-search" className="sr-only">
        Search facilities by name, address, or source identifier
      </label>
      <div className="flex flex-col items-stretch gap-2 sm:flex-row">
        <div className="relative flex-1">
          <Input
            id="site-search"
            name="q"
            type="search"
            role="combobox"
            aria-autocomplete="list"
            aria-expanded={suggestions.length > 0}
            aria-controls="site-search-suggestions"
            aria-activedescendant={
              activeIndex >= 0 ? `site-search-option-${activeIndex}` : undefined
            }
            ref={inputRef}
            value={input}
            placeholder="Search by name, place, or source ID"
            className="h-12"
            autoComplete="off"
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "ArrowDown" && suggestions.length > 0) {
                event.preventDefault();
                setActive({ list: suggestions, index: Math.min(activeIndex + 1, suggestions.length - 1) });
              } else if (event.key === "ArrowUp" && suggestions.length > 0) {
                event.preventDefault();
                setActive({ list: suggestions, index: Math.max(activeIndex - 1, -1) });
              } else if (event.key === "Enter") {
                event.preventDefault();
                const selected = activeIndex >= 0 ? suggestions[activeIndex] : undefined;
                if (selected) selectSuggestion(selected);
                else submit();
              } else if (event.key === "Escape") {
                event.preventDefault();
                setActive({ list: [], index: -1 });
                clearSuggestions();
                inputRef.current?.focus();
              }
            }}
          />
          {suggestions.length > 0 ? (
            <ul
              id="site-search-suggestions"
              role="listbox"
              className="absolute z-20 mt-14 w-full border border-border bg-white shadow-md sm:mt-1"
            >
              {suggestions.map((suggestion, index) => (
                <li
                  key={`${suggestion.type}-${suggestion.id}`}
                  id={`site-search-option-${index}`}
                  role="option"
                  aria-selected={activeIndex === index}
                >
                  <button
                    type="button"
                    tabIndex={-1}
                    className={`flex w-full flex-col items-start gap-0.5 px-3 py-2 text-left text-sm ${
                      activeIndex === index ? "bg-atlas-bg" : ""
                    }`}
                    onMouseEnter={() => setActive({ list: suggestions, index })}
                    onClick={() => selectSuggestion(suggestion)}
                  >
                    <span>{suggestion.label}</span>
                    {suggestion.secondary ? (
                      <span className="font-ui text-xs text-muted-foreground">{suggestion.secondary}</span>
                    ) : null}
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
        <Button
          type="submit"
          variant="primary"
          className="h-12 shrink-0 px-5"
          disabled={isSearching}
          onMouseDown={() => clearSuggestions()}
        >
          {isSearching ? (
            <LoaderCircle aria-hidden="true" className="size-4 animate-spin" />
          ) : (
            <Search aria-hidden="true" />
          )}
          {isSearching ? "Searching…" : "Search"}
        </Button>
      </div>
      <p aria-live="polite" className="sr-only">
        {suggestions.length > 0 ? `${suggestions.length} suggestions available.` : ""}
      </p>
    </form>
  );
}

/** Ranking metadata: did-you-mean, detected filters, and suggestions. */
export function DirectorySearchExtras() {
  const {
    didYouMean,
    appliedIntent,
    suggestedIntent,
    applySuggestedQuery,
    removeIntent,
  } = useDirectorySearch();
  if (!didYouMean && !appliedIntent.length && !suggestedIntent.length) return null;
  return (
    <div aria-live="polite" className="mt-6 space-y-2">
      {didYouMean ? (
        <p className="border border-border bg-white p-3 font-ui text-sm text-muted-foreground">
          <Sparkles aria-hidden="true" className="mr-2 inline size-4 text-primary" />
          No good match? Did you mean{" "}
          <button
            type="button"
            onClick={() => applySuggestedQuery(didYouMean)}
            className="font-semibold text-primary underline"
          >
            {didYouMean}
          </button>
          ?
        </p>
      ) : null}
      {[...appliedIntent, ...suggestedIntent].length > 0 ? (
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-ui text-xs text-muted-foreground">
            {appliedIntent.length ? "Searching for" : "You might mean"}
          </span>
          {appliedIntent.map((intent) => (
            <button
              key={`${intent.field}-${intent.value}`}
              type="button"
              onClick={() => removeIntent(intent)}
              className="inline-flex items-center gap-1 border border-primary bg-atlas-bg px-2 py-1 font-ui text-xs text-primary"
            >
              {intent.label}
              <X aria-hidden="true" className="size-3" />
              <span className="sr-only">Remove filter</span>
            </button>
          ))}
          {suggestedIntent.map((intent) => (
            <button
              key={`suggested-${intent.field}-${intent.value}`}
              type="button"
              onClick={() => applySuggestedQuery(intent.label)}
              className="inline-flex items-center gap-1 border border-dashed border-muted-foreground px-2 py-1 font-ui text-xs"
            >
              {intent.label}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}
