"""Static source registry data and rights evidence.

This module owns the declared source metadata: URLs, attribution text, rights
bases, the :class:`RealSource` record type, ``REAL_SOURCES``, and the
``source_spec`` conversion.  Acquisition and monitoring orchestration live in
:mod:`philfacilities_ingest.sources.registry`, which re-exports these names so
existing import paths keep working.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from philfacilities_core.domain.rights import (
    PUBLICATION_APPROVED,
    PUBLICATION_BLOCKED,
    RIGHTS_APPROVED_ATTRIBUTION,
    RIGHTS_APPROVED_PUBLIC,
    RIGHTS_PUBLICLY_AVAILABLE_VERIFIED,
    RIGHTS_REVIEW_REQUIRED,
)
from philfacilities_ingest.contracts import (
    DEFAULT_MINIMUM_ACCEPTANCE_RATE,
    DEFAULT_MINIMUM_ACCEPTANCE_ROWS,
    ReleaseSpec,
)
from philfacilities_ingest.sources.adapters.deped_masterlist import (
    DATASET_PAGE_URL as DEPED_MASTERLIST_DATASET_URL,
)
from philfacilities_ingest.sources.adapters.deped_masterlist import (
    OFFICIAL_PDF_URL as DEPED_MASTERLIST_URL,
)
from philfacilities_ingest.sources.adapters.deped_masterlist_detail import (
    BETTERGOV_DATASET_URL,
    KAGGLE_DATASET_URL,
)

# ---------------------------------------------------------------------------
# Rights evidence
# ---------------------------------------------------------------------------

PHILHEALTH_INDEX_URL = "https://www.philhealth.gov.ph/partners/providers/facilities/accredited/"
EBEIS_MASTERLIST_URL = "https://ebeis.deped.gov.ph/beis/reports_info/masterlist"
PHILHEALTH_RIGHTS_BASIS = (
    "PhilHealth's published site disclaimer states that its information may be used "
    "for educational or informative purposes and may be reproduced, copied or "
    "downloaded without written permission from PhilHealth. This is a terms-based "
    "publication decision, not a completed legal review; attribution is retained."
)
PHILHEALTH_ATTRIBUTION = (
    "Philippine Health Insurance Corporation (PhilHealth) — Accredited Healthcare "
    "Facilities directory"
)
PHILHEALTH_OFFICE_DIRECTORY_URL = "https://www.philhealth.gov.ph/about_us/directory/"
PHILHEALTH_OFFICE_RIGHTS_BASIS = (
    "The PhilHealth Directory of Offices is a public information page of the Philippine "
    "Health Insurance Corporation, a government-owned and controlled corporation. "
    "PhilHealth's published site disclaimer states that its information may be used for "
    "educational or informative purposes and may be reproduced, copied or downloaded "
    "without written permission from PhilHealth. PhilFacilities publishes only the "
    "institutional office name, source category, region grouping and postal address with "
    "attribution. Telephone numbers, e-mail addresses and schedule text are withheld from "
    "the public record and retained only in the private preserved artifact. This is a "
    "terms-based publication decision, not a completed legal review."
)
PHILHEALTH_OFFICE_ATTRIBUTION = (
    "Philippine Health Insurance Corporation (PhilHealth) — Directory of Offices"
)
BETTERGOV_PSGC_URL = "https://statistics.bettergov.ph/api/classification/psgc"
BETTERGOV_PSGC_RIGHTS_BASIS = (
    "BetterGov.PH publishes the classification API under CC BY-SA 4.0. The snapshot "
    "mirrors PSA PSGC Q2 2024; it is supplementary and is not the latest official PSA "
    "workbook. Attribution is retained and adaptations share the same licence."
)
BETTERGOV_PSGC_ATTRIBUTION = (
    "BetterGov.PH Classification API (CC BY-SA 4.0), derived from PSA PSGC Q2 2024"
)
BETTERGOV_STATISTICS_URL = "https://statistics.bettergov.ph/api"
BETTERGOV_POPULATION_RIGHTS_BASIS = (
    "BetterGov.PH publishes the Philippine Data Explorer's original material under "
    "CC BY-SA 4.0. The population values are saved PSA OpenSTAT snapshots reproduced "
    "without aggregation; PSA remains the authoritative source. BetterGov.PH states "
    "that its preview does not itself establish redistribution rights, so this "
    "publication decision relies on the CC BY-SA 4.0 licence for the compilation and "
    "retains the PSA table URL, release identifier and attribution. No new PSA terms "
    "review is claimed."
)
BETTERGOV_POPULATION_ATTRIBUTION = (
    "BetterGov.PH Philippine Data Explorer (CC BY-SA 4.0), sourced from PSA OpenSTAT; "
    "Philippine Statistics Authority remains the authoritative source"
)
OSM_RIGHTS_BASIS = (
    "OpenStreetMap data is made available under the Open Database License (ODbL) "
    "1.0. Attribution to OpenStreetMap contributors and the HOT/BetterGov extract is "
    "required; derivative databases remain share-alike."
)
OSM_ATTRIBUTION = "© OpenStreetMap contributors, via HOT and BetterGov.PH"
DEPED_EBEIS_RIGHTS_BASIS = (
    "The EBEIS masterlist is a public result set of the Department of Education, a "
    "government agency. RA 8293 section 176 provides that no copyright subsists in a "
    "work of the Government of the Philippines, while prior approval may be required "
    "for commercial use. PhilFacilities publishes institution-level school fields with "
    "attribution for non-commercial public-interest use. School-head names and other "
    "personal fields remain in the private source store and are not exposed by the "
    "public API. This is a documented publication decision, not a legal opinion."
)
DEPED_MASTERLIST_RIGHTS_BASIS = (
    "The Masterlist of Schools is a work of the Department of Education, a government "
    "agency. RA 8293 section 176 provides that no copyright subsists in a work of the "
    "Government of the Philippines, while prior approval may be required for commercial "
    "use. PhilFacilities publishes only institution-level school fields (BEIS School ID, "
    "Sector, and the derived ownership classification) with attribution for "
    "non-commercial public-interest use. The file contains no school-head names or other "
    "personal fields. The official DepEd URL returns HTTP 403 to automated clients, so "
    "the preserved Wayback copy of the same artifact is acquired and checksummed. This "
    "is a documented publication decision, not a legal opinion."
)
DEPED_MASTERLIST_ATTRIBUTION = (
    "Department of Education — Masterlist of Schools, SY 2020-2021 "
    "(based on LIS as of 15 January 2021)"
)
DEPED_MASTERLIST_DETAIL_RIGHTS_BASIS = (
    "BetterGov Open Data Portal dataset 41 publishes the DepEd Masterlist of "
    "Schools, SY 2020-2021 as a machine-readable CSV attributed to the Department "
    "of Education and licensed CC BY 4.0. The upstream work is a government work; "
    "RA 8293 section 176 provides that no copyright subsists in such a work, while "
    "prior approval may be required for commercial use. PhilFacilities publishes "
    "only institution-level school fields for non-commercial public-interest use "
    "with attribution, provenance, and takedown on notice. The CSV contains no "
    "school-head names or other personal fields. This is a documented publication "
    "decision, not a legal opinion."
)
DEPED_MASTERLIST_DETAIL_ATTRIBUTION = (
    "Department of Education — Masterlist of Schools, SY 2020-2021; tabular "
    "transcription via BetterGov Open Data Portal dataset 41 (CC BY 4.0)"
)
DEPED_BUKAS_RIGHTS_BASIS = (
    "The Project Bukas machine-ready files are published by the Department of "
    "Education, a government agency, for public access to school-level education "
    "data. RA 8293 section 176 provides that no copyright subsists in a work of the "
    "Government of the Philippines, while prior approval may be required for "
    "commercial use. PhilFacilities publishes only institution-level fields (school "
    "ID, name, sector, management, administrative location and offering flags) "
    "for non-commercial public-interest use with attribution, provenance and "
    "takedown on notice. Enrollment counts stay in the preserved raw release "
    "and are not published as observations. The file contains no school-head "
    "names or other personal fields. The official deped.gov.ph URL returns HTTP 403 to "
    "automated clients, so the preserved Wayback copy of the same ZIP is acquired "
    "and its SHA-256 pinned. This is a documented publication decision, not a legal "
    "opinion."
)
DEPED_BUKAS_ATTRIBUTION = "Department of Education — Project Bukas, Enrollment in SY 2024-2025"
DEPED_SHS_ARCGIS_RIGHTS_BASIS = (
    "The Senior High School point layer is published as a public, unauthenticated "
    "ArcGIS feature service by the CHED GIS office and contains institutional "
    "school records compiled from DepEd data. RA 8293 section 176 provides that no "
    "copyright subsists in a work of the Government of the Philippines, while "
    "prior approval may be required for commercial use. PhilFacilities publishes "
    "only institution-level fields (BEIS school ID, school name, sector, "
    "management subclassification, administrative names, offering classification "
    "and the published x/y point) for non-commercial public-interest use with "
    "attribution, provenance and takedown on notice. The layer's G11/G12 "
    "enrollment columns are not acquired, and no school-head or personal fields "
    "are present. Points are mapped school locations, not surveyed buildings. "
    "This is a documented publication decision, not a legal opinion."
)
DEPED_SHS_ARCGIS_ATTRIBUTION = (
    "Department of Education — Senior High School list, published through the "
    "CHED GIS feature service"
)
DEPED_MAPAARALAN_RIGHTS_BASIS = (
    "The 2019 MaPaaralan school-location table is compiled by OpenStreetMap "
    "Philippines (OSMPH) from a school-point release that the Department of "
    "Education transmitted to OSMPH for open mapping. DepEd's 2013 letter, "
    "preserved in the OSMPH repository, authorises release of the school points "
    "through OpenStreetMap. The underlying school records are a work of the "
    "Government of the Philippines; RA 8293 section 176 provides that no "
    "copyright subsists in such a work, while prior approval may be required for "
    "commercial use. OSMPH publishes no separate licence file, so PhilFacilities "
    "relies on the DepEd permission, treats OSMPH as the compiler, and publishes "
    "only institution-level fields (six-digit DepEd school ID, school name and "
    "the published point) for non-commercial public-interest use with "
    "attribution, provenance and takedown on notice. The file contains no school "
    "head, contact or learner-level fields. Points are mapped school locations, "
    "not surveyed buildings. This is a documented publication decision, not a "
    "legal opinion."
)
DEPED_MAPAARALAN_ATTRIBUTION = (
    "Department of Education — MaPaaralan Project school locations, compiled and "
    "cleaned by OpenStreetMap Philippines (OSMPH)"
)
DOH_NHFR_RIGHTS_BASIS = (
    "The National Health Facility Registry is a work of the Department of Health, a "
    "government agency. RA 8293 section 176 provides that no copyright subsists in a "
    "work of the Government of the Philippines, while prior approval may be required "
    "for commercial use. The official registry endpoint returns an access-control "
    "challenge to automated clients, so PhilFacilities acquires a preserved public "
    "copy of the official September 2026 XLSX export and pins its SHA-256. Only "
    "institution-level registry fields are published; contact details, street and "
    "building addresses, and facility-head names are deliberately discarded. "
    "Publication is for non-commercial public-interest use with attribution, "
    "provenance, and takedown on notice. This is a documented publication decision, "
    "not a legal opinion."
)
DOH_NHFR_ATTRIBUTION = (
    "Department of Health — National Health Facility Registry, September 2026 snapshot"
)
OFFICIAL_BLOCKED_BASIS = (
    "The official endpoint was reachable only through a human terms/access flow or "
    "returned an access-control challenge. No redistribution decision exists; the "
    "dataset remains blocked."
)
NLP_LIBRARIES_URL = (
    "https://web.nlp.gov.ph/wp-content/uploads/2026/01/"
    "OFFICIAL-Integrated-Directory-of-Public-Libraries-as-of-December-2025.pdf"
)
NLP_RIGHTS_BASIS = (
    "The directory is a work of the Government of the Philippines. RA 8293 section 176 "
    "provides that no copyright subsists in a government work, while prior approval may "
    "be required for commercial use. PhilFacilities publishes the institutional library "
    "fields with attribution for non-commercial public-interest use and excludes personal "
    "librarian contact fields. This is a documented publication decision, not a legal "
    "opinion."
)
NLP_ATTRIBUTION = (
    "National Library of the Philippines, Public Libraries Division — Directory of "
    "Affiliated Public Libraries in the Philippines, December 2025"
)
NATIONAL_MUSEUM_URL = (
    "https://www.nationalmuseum.gov.ph/our-museums/regional-area-and-site-museums/"
)
NATIONAL_MUSEUM_RIGHTS_BASIS = (
    "The National Museum directory and site pages are works of the Government of the "
    "Philippines. RA 8293 section 176 provides that no copyright subsists in a government "
    "work, while prior approval may be required for commercial use. PhilFacilities "
    "publishes institutional museum fields with attribution for non-commercial "
    "public-interest use. This is a documented publication decision, not a legal opinion."
)
NATIONAL_MUSEUM_ATTRIBUTION = (
    "National Museum of the Philippines — Regional, Area and Site Museums directory"
)
WIKIPEDIA_CAMPUS_URL = "https://en.wikipedia.org/wiki/"
WIKIPEDIA_CAMPUS_TERMS_URL = "https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use"
WIKIPEDIA_CAMPUS_RIGHTS_BASIS = (
    "Wikipedia text is available under the Creative Commons Attribution-ShareAlike 4.0 "
    "License (CC BY-SA 4.0). PhilFacilities reads a reviewed seed list of Philippine "
    "campus articles and publishes only factual page metadata — article title, page ID, "
    "article URL, article-level coordinates and revision identity — with attribution to "
    "Wikipedia contributors. Prose extracts remain in the private preserved artifact and "
    "are not published. Wikipedia is community-edited, not an official registry; a page "
    "does not establish ownership, current operation or public access, and its "
    "coordinates are article-level map points rather than surveyed building locations. "
    "This is a documented publication decision, not a legal opinion."
)
WIKIPEDIA_CAMPUS_ATTRIBUTION = (
    "Wikipedia contributors — curated Philippine campus articles (CC BY-SA 4.0)"
)
PHLPOST_URL = "https://phlpost.gov.ph/post-office-locator/"
PHLPOST_RIGHTS_BASIS = (
    "PHLPost is a government-owned and controlled corporation. Its public locator page "
    "carries an explicit copyright/all-rights-reserved notice. Under the product owner's "
    "public-record inclusion decision, PhilFacilities publishes only the factual locator "
    "fields needed for facility discovery (office name, province, address and listed "
    "services) with attribution, and does not republish the page's expressive content. "
    "This is a documented product decision, not a legal opinion; the source notice and a "
    "takedown route remain recorded."
)
BIR_RAO_URL = "https://bir-cdn.bir.gov.ph/BIR/pdf/RAO%20No.%206-2025.pdf"
BIR_RIGHTS_BASIS = (
    "RAO No. 006-2025 is an official issuance of the Bureau of Internal Revenue, a "
    "government agency. RA 8293 section 176 provides that no copyright subsists in a "
    "work of the Government of the Philippines, while prior approval may be required "
    "for commercial use. PhilFacilities publishes the institutional office list with "
    "attribution for non-commercial public-interest use. The PDF is image-only; OCR "
    "recovered text is stored alongside the original file and is not treated as a "
    "replacement for the official document. This is a documented publication decision, "
    "not a legal opinion."
)
BIR_ATTRIBUTION = (
    "Bureau of Internal Revenue — Revenue Administrative Order No. 006-2025, "
    "List of Revenue Regions and Revenue District Offices (9 December 2025)"
)
DSWD_CRCF_URL = "https://www.dswd.gov.ph/crcf/"
DSWD_CRCF_RIGHTS_BASIS = (
    "The DSWD Centers and Residential Care Facilities directory is a work of the "
    "Department of Social Welfare and Development, a government agency. RA 8293 "
    "section 176 provides that no copyright subsists in a work of the Government of "
    "the Philippines, while prior approval may be required for commercial use. "
    "PhilFacilities publishes institutional facility name, responsible field office "
    "and postal address with attribution for non-commercial public-interest use. No "
    "coordinates, admission rules or operational status are inferred. This is a "
    "documented publication decision, not a legal opinion."
)
DSWD_CRCF_ATTRIBUTION = (
    "Department of Social Welfare and Development — Centers and Residential Care "
    "Facilities (CRCF) directory"
)
SSS_BRANCH_LOCATOR_URL = "https://www.sss.gov.ph/sss-branch-locator/"
SSS_RIGHTS_BASIS = (
    "The SSS branch locator is a public directory published by the Social Security "
    "System, a government-owned and controlled corporation. No explicit prohibition, "
    "access control or terms-of-use restriction was found on the locator or its JSON "
    "endpoints. RA 8293 section 176 provides that no copyright subsists in a work of "
    "the Government of the Philippines, while prior approval may be required for "
    "commercial use. PhilFacilities publishes the factual branch name, postal address "
    "and region for non-commercial public-interest use with attribution and "
    "takedown-on-notice. Contact-person names, e-mail addresses and telephone/fax "
    "strings remain in the private preserved artifact and are not exposed. This is a "
    "documented publication decision, not a legal opinion."
)
SSS_ATTRIBUTION = "Social Security System — SSS Branch Locator"
PAGASA_AWS_URL = "https://bagong.pagasa.dost.gov.ph/automated-weather-station"
PAGASA_AWS_RIGHTS_BASIS = (
    "The PAGASA automated-weather-station page is a public information service of the "
    "Philippine Atmospheric, Geophysical and Astronomical Services Administration, a "
    "government agency under DOST. No explicit prohibition or access control was found "
    "on the page. RA 8293 section 176 provides that no copyright subsists in a work of "
    "the Government of the Philippines, while prior approval may be required for "
    "commercial use. PhilFacilities publishes only the factual station identity (site "
    "ID, site name and source last-updated value) with attribution for non-commercial "
    "public-interest use. The live readings are preserved in the private release "
    "artifact as acquisition evidence and are not presented as a real-time service or "
    "as current weather. No coordinates are present in the source. This is a documented "
    "publication decision, not a legal opinion."
)
PAGASA_AWS_ATTRIBUTION = (
    "Philippine Atmospheric, Geophysical and Astronomical Services Administration "
    "(PAGASA) — Automated Weather Station network"
)
NBI_OFFICES_URL = "https://nbi.gov.ph/regional-district-offices/"
NBI_RIGHTS_BASIS = (
    "The NBI Regional & District Offices page is a public directory published by the "
    "National Bureau of Investigation, an agency under the Department of Justice. The "
    "page footer states that all content is in the public domain unless otherwise "
    "stated. PhilFacilities publishes only the factual office name, region, postal "
    "location and map-embed coordinates with attribution. Regional director/agent-in-"
    "charge names, telephone numbers and protected e-mail values are personal or "
    "contact data and are retained only in the private source artifact. Map coordinates "
    "are approximate and are not presented as field-verified building coordinates. This "
    "is a documented publication decision, not a legal opinion."
)
NBI_ATTRIBUTION = "National Bureau of Investigation — Regional & District Offices"
NHA_DOH_HF_URL = (
    "https://maps.nha.gov.ph/geoserver/NHA_PH/ows?service=WFS&version=1.0.0"
    "&request=GetFeature&typeName=NHA_PH:DOH%20HF&outputFormat=application/json"
)
NHA_PROJECT_URL = (
    "https://maps.nha.gov.ph/geoserver/NHA_PH/ows?service=WFS&version=1.0.0"
    "&request=GetFeature&typeName=NHA_PH:NHA_Project_Loc&outputFormat=application/json"
)
NHA_LANDHOLDINGS_URL = (
    "https://maps.nha.gov.ph/geoserver/NHA_PH/ows?service=WFS&version=1.0.0"
    "&request=GetFeature&typeName=NHA_PH:NHA%20LANDHOLDINGS&outputFormat=application/json"
)
NHA_RIGHTS_BASIS = (
    "The National Housing Authority publishes this GeoServer WFS layer on a public, "
    "unauthenticated endpoint. No explicit prohibition, login, form or licence gate was "
    "found on the endpoint or the NHA site. Under the product owner's public-record "
    "inclusion decision, PhilFacilities publishes the institutional facility fields with "
    "provenance and attribution, and records a takedown-on-notice route. This is a "
    "documented publication decision, not a legal opinion; the layer is labelled a "
    "partial alternate route for the blocked DOH NHFR, not the official registry."
)
NHA_ATTRIBUTION = (
    "National Housing Authority — NHA_PH GeoServer, 'DOH HF' layer (accessed 16 November "
    "2026); an official but partial alternate route for the DOH National Health Facility "
    "Registry"
)
LRTA_DISTANCE_URL = "https://www.lrta.gov.ph/distance-between-stations/"
LRTA_RIGHTS_BASIS = (
    "The Light Rail Transit Authority is a government-owned and controlled corporation. "
    "Its public Distance Between Stations page is an official government work. RA 8293 "
    "section 176 provides that no copyright subsists in a work of the Government of the "
    "Philippines, while prior approval may be required for commercial use. PhilFacilities "
    "publishes the derived station names and interval distances with attribution for "
    "non-commercial public-interest use. The page is not a complete station inventory and "
    "supplies no coordinates, opening dates or operating status."
)
LRTA_ATTRIBUTION = (
    "Light Rail Transit Authority — Distance Between Stations, Line 1 and Line 2 "
    "(page modified 15 October 2026)"
)
MRT3_STATIONS_URL = "https://www.mrt3.com/index.php/menu-stations"
MRT3_RIGHTS_BASIS = (
    "The MRT-3 official site publishes its station carousel as a public information "
    "service for a government-owned rail line. The page names 13 stations and gives "
    "landmark descriptions, but is not dated as a current station inventory and carries "
    "older station labels. PhilFacilities publishes the station names with attribution "
    "for non-commercial public-interest use and preserves the source labels; no "
    "coordinates, addresses, fares, opening dates or operating status are inferred."
)
MRT3_ATTRIBUTION = "Metro Rail Transit Line 3 — MRT-3 Stations (official site)"
BUCOR_OPPF_URL = "https://bucor.gov.ph/?page_id=303"
BUCOR_RIGHTS_BASIS = (
    "The Bureau of Corrections publishes the OPPF facilities page as a public "
    "information service. The site footer states that all content is in the public "
    "domain unless otherwise stated. PhilFacilities publishes only the facility name "
    "and the official detail-page link. No addresses, coordinates, population, "
    "security arrangements or personal data are extracted. The page is a seven-"
    "facility directory subset, not a national corrections register."
)
BUCOR_ATTRIBUTION = "Bureau of Corrections — OPPF facilities"
PRC_LOCATOR_URL = "https://info.prc.gov.ph/prc-office-locator/regional-offices"
PRC_RIGHTS_BASIS = (
    "The Professional Regulation Commission publishes its office locator as a public "
    "information service on an official government subdomain. The page supplies "
    "office names, short address labels and embedded map pins. No login, form, "
    "licence gate or explicit prohibition was found. RA 8293 section 176 provides "
    "that no copyright subsists in a work of the Government of the Philippines, "
    "while prior approval may be required for commercial use. PhilFacilities "
    "publishes the factual office name, address label and map-pin coordinates with "
    "attribution for non-commercial public-interest use. The page is a regional-"
    "office directory subset, not a complete service-counter inventory, and the map "
    "pin is not a surveyed building location."
)
PRC_ATTRIBUTION = (
    "Professional Regulation Commission — Office Locator, Regional Offices "
    "(accessed 16 November 2026)"
)
DOE_LOEPP_RIGHTS_BASIS = (
    "The Department of Energy publishes dated 'List of Existing Power Plants' PDFs "
    "through its official website and public media endpoint. No login, form, licence "
    "gate or explicit prohibition was found on the list page or the linked files. "
    "RA 8293 section 176 provides that no copyright subsists in a work of the "
    "Government of the Philippines, while prior approval may be required for "
    "commercial use. PhilFacilities publishes the factual facility name, DOE code, "
    "resource/technology, capacity, location labels, operator/owner labels and "
    "commissioning date with attribution for non-commercial public-interest use. "
    "Inclusion in the list is registry evidence only and is not an operating-status "
    "claim. No coordinates, PSGC codes or legal-ownership conclusions are inferred."
)
DOE_LOEPP_ATTRIBUTION = (
    "Department of Energy — List of Existing Power Plants (grid-connected Luzon, "
    "Visayas and Mindanao as of 30 September 2026; off-grid as of 30 April 2026)"
)
NMIS_NARIS_URL = "https://naris.nmis.gov.ph/"
NMIS_NARIS_RIGHTS_BASIS = (
    "NARIS is the National Meat Inspection Service's public accreditation directory. "
    "The page carries an 'All rights reserved' notice but publishes factual "
    "establishment name, LTO number, establishment type and postal address. Under "
    "docs/14 and ADR 0008, PhilFacilities publishes only those factual fields with "
    "attribution and takedown-on-notice; it does not copy expressive page content and "
    "does not treat the notice as an automatic bar. The page currently returns a WAF "
    "challenge or TLS failure on recheck, so the verified 15 November 2026 artifact is "
    "the release of record. This is a documented product decision, not a legal opinion."
)
NMIS_NARIS_ATTRIBUTION = "National Meat Inspection Service — NARIS Accredited Meat Establishments"
QUEZON_CITY_DIRECTORY_URL = "https://quezoncity.gov.ph/qc-barangays/"
QUEZON_CITY_RIGHTS_BASIS = (
    "The Quezon City Government, a local government unit, publishes its health-centre "
    "and barangay directories as public web pages. No explicit prohibition, access "
    "control or terms-of-use restriction was found on the inspected pages. RA 8293 "
    "section 176 provides that no copyright subsists in a work of the Government of the "
    "Philippines, while prior approval may be required for commercial use. "
    "PhilFacilities publishes only reviewed institutional fields (facility or barangay "
    "name, category, postal address, district and, where the LGU itself publishes a "
    "Google Maps place link, map-geocoded coordinates) for non-commercial "
    "public-interest use with attribution and takedown-on-notice. Health-centre "
    "telephone numbers, barangay officials, e-mail addresses and social-media links are "
    "withheld. COVID-19 swab-testing designations, administrative health offices and "
    "barangay pages without explicit Barangay Hall evidence are not converted into "
    "facility records. This is a documented publication decision, not a legal opinion."
)
QUEZON_CITY_ATTRIBUTION = "Quezon City Government — Health Center directory and Barangay Directory"
QUEZON_CITY_PLACES_URL = "https://quezoncity.gov.ph/places/"
QUEZON_CITY_PLACES_RIGHTS_BASIS = (
    "The Quezon City Government publishes its Places to Visit directory as public web "
    "pages and exposes the same public place entries through its search endpoint. No "
    "explicit prohibition, access control or terms-of-use restriction was found on the "
    "inspected pages. RA 8293 section 176 provides that no copyright subsists in a work "
    "of the Government of the Philippines, while prior approval may be required for "
    "commercial use. PhilFacilities publishes only reviewed institutional fields "
    "(facility name, postal address, published operating hours, admission-fee text and "
    "coordinates from a Google Maps link embedded on the official page) for "
    "non-commercial public-interest use with attribution and takedown-on-notice. "
    "Telephone numbers, e-mail addresses, contact-person names and social-media links "
    "are withheld. Library pages are not re-ingested because the National Library of the "
    "Philippines directory already covers those branches; museum, church, commercial, "
    "campus and monument pages are outside this release's scope. This is a documented "
    "publication decision, not a legal opinion."
)
QUEZON_CITY_PLACES_ATTRIBUTION = (
    "Quezon City Government — Places to Visit directory (parks and public market subset)"
)
MANDALUYONG_DIRECTORY_URL = "https://mandaluyong.gov.ph/government/barangays/"
MANDALUYONG_RIGHTS_BASIS = (
    "The Mandaluyong City Government, a local government unit, publishes its barangay "
    "directory as a public web page. No explicit prohibition, access control or "
    "terms-of-use restriction was found on the inspected page. RA 8293 section 176 "
    "provides that no copyright subsists in a work of the Government of the Philippines, "
    "while prior approval may be required for commercial use. PhilFacilities publishes "
    "only reviewed institutional fields (barangay name, district, published barangay "
    "code and office address) for non-commercial public-interest use with attribution "
    "and takedown-on-notice. Telephone numbers and chairperson names are withheld. The "
    "source labels an office address, not a barangay hall; no hall subtype or walk-in "
    "access is inferred. This is a documented publication decision, not a legal opinion."
)
MANDALUYONG_ATTRIBUTION = "City Government of Mandaluyong — Barangay Directory"
CAINTA_HEALTH_URL = "https://www.cainta.gov.ph/healthcentersandservices2025"
CAINTA_RIGHTS_BASIS = (
    "The Municipality of Cainta, a local government unit, publishes its health-centre "
    "landing page and six Rural Health Unit pages as public web pages. No explicit "
    "prohibition, access control or terms-of-use restriction was found on the inspected "
    "pages. RA 8293 section 176 provides that no copyright subsists in a work of the "
    "Government of the Philippines, while prior approval may be required for commercial "
    "use. PhilFacilities publishes only reviewed institutional fields (health-centre "
    "name, RHU/BHS source label, barangay and postal address) for non-commercial "
    "public-interest use with attribution and takedown-on-notice. Telephone numbers, "
    "e-mail addresses and personal names are withheld. No coordinates, office hours, "
    "walk-in access rules or current operating status are inferred. This is a documented "
    "publication decision, not a legal opinion."
)
CAINTA_ATTRIBUTION = "Municipality of Cainta, Rizal — Health Centers and Other Services"
PASAY_HEALTH_URL = "https://pasay.gov.ph/programa/health-care/"
PASAY_RIGHTS_BASIS = (
    "The Pasay City Government, a local government unit, publishes its health-care "
    "programme page as a public web page. No explicit prohibition, access control or "
    "terms-of-use restriction was found on the inspected page. RA 8293 section 176 "
    "provides that no copyright subsists in a work of the Government of the Philippines, "
    "while prior approval may be required for commercial use. PhilFacilities publishes "
    "only reviewed institutional fields (facility name, published service label and "
    "postal address) for non-commercial public-interest use with attribution and "
    "takedown-on-notice. Telephone numbers are withheld. No coordinates, office hours, "
    "walk-in access rules or current operating status are inferred. This is a documented "
    "publication decision, not a legal opinion."
)
PASAY_ATTRIBUTION = "Pasay City Government — Mga Health Center ng Lungsod Pasay"
PPA_PORT_LIST_URL = (
    "https://ppa.com.ph/sites/default/files/List%20of%20Ports%20covered%20in%20PPA%20Statistics.pdf"
)
PPA_RIGHTS_BASIS = (
    "The List of Ports Covered in PPA Statistics is a published work of the Philippine "
    "Ports Authority, a government-owned and controlled corporation. RA 8293 section "
    "176 provides that no copyright subsists in a work of the Government of the "
    "Philippines, while prior approval may be required for commercial use. "
    "PhilFacilities publishes the factual port name, PMO/region hierarchy, RORO and "
    "NON-RORO marks, remarks and private/government group with attribution for "
    "non-commercial public-interest use. No coordinates, berth capacity, owner names "
    "or operational status are inferred. This is a documented publication decision, "
    "not a legal opinion."
)
PPA_ATTRIBUTION = "Philippine Ports Authority — List of Ports Covered in PPA Statistics"
DTI_NEGOSYO_FINDER_URL = "https://negosyocenter.dti.gov.ph/negosyo-center-directory"
DTI_NEGOSYO_API_URL = "https://negosyocenter.dti.gov.ph/api/negosyo-centers/regions-overview"
DTI_NEGOSYO_TERMS_URL = "https://negosyocenter.dti.gov.ph/terms-and-conditions"
DTI_NEGOSYO_RIGHTS_BASIS = (
    "The DTI Negosyo Center finder and its public JSON endpoints publish the official "
    "center directory. DTI's Terms and Conditions state that information posted on the "
    "DTI Web may be quoted or reproduced in whole or in part provided that DTI is duly "
    "informed/credited, while reselling, redistributing or creating derivative works for "
    "commercial purposes requires DTI's written consent. PhilFacilities publishes the "
    "factual center name, postal address, region/province/city labels and source active "
    "flag for non-commercial public-interest use with attribution and takedown-on-notice. "
    "Phone and email values are withheld from the public record. This is a documented "
    "product decision, not a legal opinion."
)
DTI_NEGOSYO_ATTRIBUTION = "Department of Trade and Industry — Negosyo Center finder"
CHED_HEIDA_DIRECTORY_URL = "https://heida.ched.gov.ph/hei-directory"
CHED_HEIDA_RIGHTS_BASIS = (
    "The CHED HEIDA public HEI directory is a publicly available, server-rendered "
    "directory published by the Commission on Higher Education, a government agency. "
    "No explicit prohibition, access control or terms-of-use restriction was found on "
    "the directory pages. RA 8293 section 176 provides that no copyright subsists in a "
    "work of the Government of the Philippines, while prior approval may be required "
    "for commercial use. PhilFacilities publishes only reviewed institutional fields "
    "(name, CHED code, institutional type, address and region) for non-commercial "
    "public-interest use with attribution and takedown-on-notice. Contact details and "
    "institutional-head names are discarded during acquisition. This is a documented "
    "publication decision under the root inclusion policy, not a legal opinion."
)
CHED_HEIDA_ATTRIBUTION = (
    "Commission on Higher Education — HEIDA Higher Education Institution Directory"
)


@dataclass(frozen=True)
class RealSource:
    key: str
    agency_code: str
    agency_name: str
    dataset_slug: str
    dataset_name: str
    source_url: str
    access_method: str
    update_pattern: str
    rights: str
    rights_basis: str
    attribution_text: str | None = None
    personal_data_status: str | None = None
    requested_publication_status: str | None = None
    license_identifier: str | None = None
    terms_url: str | None = None
    authority_level: str | None = None
    coverage_scope: str | None = None
    coverage_note: str | None = None
    is_geography: bool = False
    note: str | None = None
    description: str | None = None
    minimum_acceptance_rate: float = DEFAULT_MINIMUM_ACCEPTANCE_RATE
    minimum_acceptance_rows: int = DEFAULT_MINIMUM_ACCEPTANCE_ROWS


REAL_SOURCES: dict[str, RealSource] = {
    "psa-psgc": RealSource(
        key="psa-psgc",
        agency_code="psa",
        agency_name="Philippine Statistics Authority",
        dataset_slug="psgc-official",
        dataset_name="Philippine Standard Geographic Code (official PSA workbook)",
        source_url="https://psa.gov.ph/classification/psgc",
        access_method="official_workbook",
        update_pattern="quarterly",
        rights=RIGHTS_REVIEW_REQUIRED,
        rights_basis=OFFICIAL_BLOCKED_BASIS,
        requested_publication_status=PUBLICATION_BLOCKED,
        note="Official Q3 2026 workbook returned HTTP 403 behind Cloudflare on 15 Nov 2026.",
    ),
    "bettergov-psgc": RealSource(
        key="bettergov-psgc",
        agency_code="bettergov",
        agency_name="BetterGov.PH",
        dataset_slug="psgc-bettergov-q2-2024",
        dataset_name="PSGC Q2 2024 snapshot (BetterGov Classification API)",
        source_url=BETTERGOV_PSGC_URL,
        access_method="public_api",
        update_pattern="quarterly snapshot",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=BETTERGOV_PSGC_RIGHTS_BASIS,
        attribution_text=BETTERGOV_PSGC_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        license_identifier="CC-BY-SA-4.0",
        terms_url="https://statistics.bettergov.ph/api",
        is_geography=True,
        note=(
            "Supplementary mirror of PSA PSGC Q2 2024, not the latest official PSA "
            "release. Codes are preserved as strings."
        ),
    ),
    "bettergov-population": RealSource(
        key="bettergov-population",
        agency_code="bettergov",
        agency_name="BetterGov.PH / Philippine Statistics Authority",
        dataset_slug="psa-census-2024-population",
        dataset_name=(
            "2024 Census of Population: total population, household population and "
            "number of households by province, city, municipality and barangay"
        ),
        source_url=BETTERGOV_STATISTICS_URL,
        access_method="public_json_api",
        update_pattern="saved PSA OpenSTAT snapshot; checked periodically",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=BETTERGOV_POPULATION_RIGHTS_BASIS,
        attribution_text=BETTERGOV_POPULATION_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        license_identifier="CC-BY-SA-4.0",
        terms_url="https://statistics.bettergov.ph/about",
        note=(
            "One statistical release per region. Values are saved PSA OpenSTAT "
            "snapshots; PSA remains the authoritative source. Counts are persons "
            "or households as labelled, not facility attributes."
        ),
    ),
    "philhealth": RealSource(
        key="philhealth",
        agency_code="philhealth",
        agency_name="Philippine Health Insurance Corporation",
        dataset_slug="philhealth-accredited-providers",
        dataset_name="PhilHealth accredited healthcare facilities (provider catalogue)",
        source_url=PHILHEALTH_INDEX_URL,
        access_method="public_html_index",
        update_pattern="monthly",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=PHILHEALTH_RIGHTS_BASIS,
        attribution_text=PHILHEALTH_ATTRIBUTION,
        personal_data_status="business_contact_information",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=PHILHEALTH_INDEX_URL,
        note="One dataset release is created per provider-category PDF.",
    ),
    "philhealth-offices": RealSource(
        key="philhealth-offices",
        agency_code="philhealth",
        agency_name="Philippine Health Insurance Corporation",
        dataset_slug="philhealth-office-directory",
        dataset_name="PhilHealth Directory of Offices",
        source_url=PHILHEALTH_OFFICE_DIRECTORY_URL,
        access_method="public_html_directory",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=PHILHEALTH_OFFICE_RIGHTS_BASIS,
        attribution_text=PHILHEALTH_OFFICE_ATTRIBUTION,
        personal_data_status="phone_email_and_schedule_withheld_from_public_record",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=PHILHEALTH_OFFICE_DIRECTORY_URL,
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "The official Directory of Offices lists 19 regional-office groups with "
            "regional/branch offices, LHIOs, satellite offices, PhilHealth Express "
            "counters, service desks, business centres and one-stop service centres. "
            "The page does not state that every office, partner counter or extension "
            "point is included, and it supplies no coordinates, PSGC codes, office "
            "hours or current operating status."
        ),
        note=(
            "Server-rendered accordion directory. Office name, source section/category, "
            "region grouping and postal address are published; telephone numbers, e-mail "
            "addresses and schedule text stay in the private raw artifact. Entries with no "
            "postal address remain published with a missing-address warning rather than an "
            "invented location. Express counters and service desks are modelled as facility "
            "units; regional/branch/LHIO offices as facilities."
        ),
    ),
    "osm-health": RealSource(
        key="osm-health",
        agency_code="osm",
        agency_name="OpenStreetMap contributors (via HOT and BetterGov.PH)",
        dataset_slug="osm-health-facilities",
        dataset_name="OpenStreetMap health facilities (HOT Philippines extract)",
        source_url=(
            "https://production-raw-data-api.s3.amazonaws.com/ISO3/PHL/_layers/osm/"
            "health_facilities.parquet"
        ),
        access_method="public_geoparquet",
        update_pattern="irregular snapshot",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=OSM_RIGHTS_BASIS,
        attribution_text=OSM_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        license_identifier="ODbL-1.0",
        terms_url="https://opendatacommons.org/licenses/odbl/1-0/",
        note=(
            "Crowd-sourced map features, not an official government registry. Coordinates "
            "are bbox-centre map geocodes and record status is unknown."
        ),
    ),
    "osm-education": RealSource(
        key="osm-education",
        agency_code="osm",
        agency_name="OpenStreetMap contributors (via HOT and BetterGov.PH)",
        dataset_slug="osm-education-facilities",
        dataset_name="OpenStreetMap education facilities (HOT Philippines extract)",
        source_url=(
            "https://production-raw-data-api.s3.amazonaws.com/ISO3/PHL/_layers/osm/"
            "education_facilities.parquet"
        ),
        access_method="public_geoparquet",
        update_pattern="irregular snapshot",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=OSM_RIGHTS_BASIS,
        attribution_text=OSM_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        license_identifier="ODbL-1.0",
        terms_url="https://opendatacommons.org/licenses/odbl/1-0/",
        note=(
            "Crowd-sourced map features, not an official DepEd list. Coordinates are "
            "bbox-centre map geocodes and record status is unknown."
        ),
    ),
    "osm-points-of-interest": RealSource(
        key="osm-points-of-interest",
        agency_code="osm",
        agency_name="OpenStreetMap contributors (via HOT and BetterGov.PH)",
        dataset_slug="osm-public-service-facilities",
        dataset_name=(
            "OpenStreetMap public-service facilities (HOT Philippines points-of-interest layer)"
        ),
        source_url=(
            "https://production-raw-data-api.s3.amazonaws.com/ISO3/PHL/_layers/osm/"
            "points_of_interest.parquet"
        ),
        access_method="public_geoparquet",
        update_pattern="irregular snapshot",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=OSM_RIGHTS_BASIS,
        attribution_text=OSM_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        license_identifier="ODbL-1.0",
        terms_url="https://opendatacommons.org/licenses/odbl/1-0/",
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "Named features only. Selected tags: fire station, police, town hall, "
            "public building, post office, courthouse, prison, marketplace, library, "
            "community centre, social facility, arts centre, bus station, museum and "
            "gallery. Coverage and completeness are crowd-sourced and unknown."
        ),
        note=(
            "Crowd-sourced map features used as an alternate route where official "
            "registries are blocked. Coordinates are bbox-centre map geocodes and "
            "operational status is unknown."
        ),
    ),
    "osm-pbf-facilities": RealSource(
        key="osm-pbf-facilities",
        agency_code="osm",
        agency_name="OpenStreetMap contributors (via Geofabrik)",
        dataset_slug="osm-pbf-facilities",
        dataset_name=("OpenStreetMap filtered facility features (Geofabrik Philippines extract)"),
        source_url="https://download.geofabrik.de/asia/philippines-latest.osm.pbf",
        access_method="public_pbf",
        update_pattern="daily snapshot",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=OSM_RIGHTS_BASIS,
        attribution_text="© OpenStreetMap contributors, via Geofabrik",
        requested_publication_status=PUBLICATION_APPROVED,
        license_identifier="ODbL-1.0",
        terms_url="https://opendatacommons.org/licenses/odbl/1-0/",
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "Named government, public-space/recreation, emergency/DRM, healthcare, "
            "library, market, justice and selected civic features. A filtered extract "
            "of a Geofabrik Philippines PBF snapshot; crowd-sourced coverage is "
            "incomplete and not an official registry."
        ),
        note=(
            "Alternate coverage for blocked official registers. Way coordinates are "
            "means of mapped nodes and are labelled map_geocoded. Ownership, opening "
            "and operational status are never inferred."
        ),
    ),
    "osm-airports": RealSource(
        key="osm-airports",
        agency_code="osm",
        agency_name="OpenStreetMap contributors (via HOT and BetterGov.PH)",
        dataset_slug="osm-airports",
        dataset_name="OpenStreetMap airports, heliports and terminals (HOT Philippines extract)",
        source_url=(
            "https://production-raw-data-api.s3.amazonaws.com/ISO3/PHL/_layers/osm/airports.parquet"
        ),
        access_method="public_geoparquet",
        update_pattern="irregular snapshot",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=OSM_RIGHTS_BASIS,
        attribution_text=OSM_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        license_identifier="ODbL-1.0",
        terms_url="https://opendatacommons.org/licenses/odbl/1-0/",
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "Named aerodromes, helipads and airport terminals only; runways, taxiways "
            "and navigation aids are excluded. Crowd-sourced coverage is incomplete."
        ),
        note=(
            "Alternate coverage for blocked CAAP/DOTr sources. Not an official aerodrome "
            "registry; operator and operating status are not inferred."
        ),
    ),
    "osm-sea-ports": RealSource(
        key="osm-sea-ports",
        agency_code="osm",
        agency_name="OpenStreetMap contributors (via HOT and BetterGov.PH)",
        dataset_slug="osm-sea-ports",
        dataset_name="OpenStreetMap sea ports and ferry terminals (HOT Philippines extract)",
        source_url=(
            "https://production-raw-data-api.s3.amazonaws.com/ISO3/PHL/_layers/osm/"
            "sea_ports.parquet"
        ),
        access_method="public_geoparquet",
        update_pattern="irregular snapshot",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=OSM_RIGHTS_BASIS,
        attribution_text=OSM_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        license_identifier="ODbL-1.0",
        terms_url="https://opendatacommons.org/licenses/odbl/1-0/",
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "Named ferry terminals and port/harbour features only. Crowd-sourced "
            "coverage is incomplete and ownership/operator is often unrecorded."
        ),
        note=(
            "Alternate transport coverage alongside the official PPA port list. Not a "
            "port census; no berth, capacity or operating-status claim is made."
        ),
    ),
    "osm-railways": RealSource(
        key="osm-railways",
        agency_code="osm",
        agency_name="OpenStreetMap contributors (via HOT and BetterGov.PH)",
        dataset_slug="osm-railway-stations",
        dataset_name="OpenStreetMap railway stations (HOT Philippines extract)",
        source_url=(
            "https://production-raw-data-api.s3.amazonaws.com/ISO3/PHL/_layers/osm/railways.parquet"
        ),
        access_method="public_geoparquet",
        update_pattern="irregular snapshot",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=OSM_RIGHTS_BASIS,
        attribution_text=OSM_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        license_identifier="ODbL-1.0",
        terms_url="https://opendatacommons.org/licenses/odbl/1-0/",
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "Named railway stations and halts only; rail lines and unnamed features are "
            "excluded. Crowd-sourced coverage is incomplete."
        ),
        note=(
            "Alternate coverage for blocked PNR/DOTr station sources. Not an official "
            "rail inventory; operating status and current station names are not inferred."
        ),
    ),
    "deped-ebeis": RealSource(
        key="deped-ebeis",
        agency_code="deped",
        agency_name="Department of Education",
        dataset_slug="deped-ebeis-masterlist-ncr",
        dataset_name="DepEd EBEIS school masterlist (NCR result set)",
        source_url=EBEIS_MASTERLIST_URL,
        access_method="public_html_form",
        update_pattern="school year",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=DEPED_EBEIS_RIGHTS_BASIS,
        attribution_text=(
            "Department of Education — Enhanced Basic Education Information System "
            "(EBEIS) school masterlist"
        ),
        personal_data_status="school_head_names_retained_privately_not_published",
        requested_publication_status=PUBLICATION_APPROVED,
        note=(
            "NCR is the verified result set (5,055 rows on 15 Nov 2026). The public "
            "result page has no explicit reuse licence and contains school-head names; "
            "only institution-level fields are published under the government-work "
            "basis, while the raw acquisition artifact remains private."
        ),
    ),
    "deped-masterlist-2020": RealSource(
        key="deped-masterlist-2020",
        agency_code="deped",
        agency_name="Department of Education",
        dataset_slug="deped-masterlist-sy2020-2021",
        dataset_name="DepEd Masterlist of Schools, SY 2020-2021",
        source_url=DEPED_MASTERLIST_URL,
        access_method="public_pdf",
        update_pattern="school year",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=DEPED_MASTERLIST_RIGHTS_BASIS,
        attribution_text=DEPED_MASTERLIST_ATTRIBUTION,
        personal_data_status="institution_level_only",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=DEPED_MASTERLIST_DATASET_URL,
        minimum_acceptance_rate=0.999,
        minimum_acceptance_rows=60000,
        note=(
            "Official 544-page PDF (60,924 rows) published 9 June 2021. The DepEd "
            "URL currently returns HTTP 403 to automated clients; acquisition falls "
            "back to the preserved Wayback copy (SHA-256 "
            "461a96d3fa2bca1f046ac4fb5c5ea1b7430e2f190c7253fe54f64dfdf87547d5). "
            "Rows are matched by exact six-digit BEIS School ID and fill only missing "
            "ownership, classification, and school-sector fields. They never rename "
            "a facility or replace an established classification. A third-party "
            "transcription was used only to validate the parser output, not as a "
            "published source."
        ),
    ),
    "deped-masterlist-2020-detail": RealSource(
        key="deped-masterlist-2020-detail",
        agency_code="deped",
        agency_name="Department of Education",
        dataset_slug="deped-masterlist-sy2020-2021-detail",
        dataset_name="DepEd Masterlist of Schools, SY 2020-2021 — tabular detail",
        source_url=BETTERGOV_DATASET_URL,
        access_method="public_csv",
        update_pattern="school year",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=DEPED_MASTERLIST_DETAIL_RIGHTS_BASIS,
        attribution_text=DEPED_MASTERLIST_DETAIL_ATTRIBUTION,
        personal_data_status="institution_level_only",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=KAGGLE_DATASET_URL,
        minimum_acceptance_rate=0.999,
        minimum_acceptance_rows=60000,
        coverage_scope="NATIONAL",
        note=(
            "BetterGov Open Data Portal dataset 41, a CC BY 4.0 CSV transcription "
            "of the official DepEd masterlist (60,924 rows). The CSV preserves "
            "division, district, legislative district, settlement type, "
            "school-management class and combined offering classification that "
            "are clipped or absent in the PDF. Rows are matched by exact six-digit "
            "BEIS School ID and fill only missing values; they never rename a "
            "facility or create an unmatched school."
        ),
    ),
    "deped-machine-ready": RealSource(
        key="deped-machine-ready",
        agency_code="deped",
        agency_name="Department of Education",
        dataset_slug="deped-machine-ready-files",
        dataset_name="DepEd Machine-Ready Files",
        source_url="https://www.deped.gov.ph/machine-ready-files/",
        access_method="human_download",
        update_pattern="school year",
        rights=RIGHTS_REVIEW_REQUIRED,
        rights_basis=OFFICIAL_BLOCKED_BASIS,
        requested_publication_status=PUBLICATION_BLOCKED,
        note="Official download flow is not automated; terms/feedback flow was not completed.",
    ),
    "deped-bukas-enrollment": RealSource(
        key="deped-bukas-enrollment",
        agency_code="deped",
        agency_name="Department of Education",
        dataset_slug="deped-project-bukas-enrollment-sy2024-2025",
        dataset_name="DepEd Project Bukas — Enrollment in SY 2024-2025",
        source_url=("https://www.deped.gov.ph/wp-content/uploads/Enrollment-in-SY-2024-2025.zip"),
        access_method="public_archived_zip",
        update_pattern="school year",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=DEPED_BUKAS_RIGHTS_BASIS,
        attribution_text=DEPED_BUKAS_ATTRIBUTION,
        personal_data_status="institution_level_only",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url="https://www.deped.gov.ph/machine-ready-files/",
        coverage_scope="NATIONAL",
        coverage_note=(
            "One row for each of 60,129 schools in the SY 2024-2025 enrollment "
            "release, including public, private, SUC/LUC and Philippine Schools "
            "Overseas. The file supplies administrative location names and "
            "offering flags but no coordinates or PSGC codes. Enrollment is "
            "reported by grade/strand and sex; a zero is not a missing value."
        ),
        minimum_acceptance_rate=0.999,
        minimum_acceptance_rows=60000,
        note=(
            "Official school-level enrollment, sector, management, division, "
            "district and offering release. The official deped.gov.ph URL returns "
            "HTTP 403 to automated clients; acquisition reads the preserved "
            "Wayback copy of the same ZIP (SHA-256 "
            "fd5dd74a62b828608c62335b7c324ddf05be58e3f05465fee68854795f5b1a92) "
            "and rejects any checksum change. Rows link by exact six-digit school "
            "ID and fill only missing profile values. Enrollment counts stay in "
            "the preserved raw release. Registry presence is not proof of "
            "current operation."
        ),
    ),
    "deped-shs-arcgis": RealSource(
        key="deped-shs-arcgis",
        agency_code="deped",
        agency_name="Department of Education",
        dataset_slug="deped-shs-arcgis",
        dataset_name="DepEd Senior High Schools — CHED GIS layer",
        source_url=(
            "https://services5.arcgis.com/KIpFXsYgUlJPgoun/arcgis/rest/services/"
            "CHEDDepEdTesda_WFL1/FeatureServer/2"
        ),
        access_method="public_arcgis_feature_service",
        update_pattern="school year",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=DEPED_SHS_ARCGIS_RIGHTS_BASIS,
        attribution_text=DEPED_SHS_ARCGIS_ATTRIBUTION,
        personal_data_status="institution_level_only",
        requested_publication_status=PUBLICATION_APPROVED,
        coverage_scope="NATIONAL",
        coverage_note=(
            "One point for each of 7,886 DepEd senior high schools, with the "
            "official six-digit BEIS school ID and administrative names. The "
            "layer does not publish a reference school year, a PSGC code or a "
            "building-level point."
        ),
        minimum_acceptance_rate=0.999,
        minimum_acceptance_rows=7000,
        note=(
            "Public, unauthenticated ArcGIS layer owned by chedgis_admin. All "
            "7,886 school IDs are already present in the DepEd EBEIS masterlist; "
            "rows therefore enrich existing facilities by exact six-digit ID. "
            "G11/G12 enrollment columns are deliberately excluded from "
            "acquisition; enrollment counts stay in the raw source releases "
            "only. No PSGC code, operating status or building-level precision "
            "is inferred."
        ),
    ),
    "deped-mapaaralan": RealSource(
        key="deped-mapaaralan",
        agency_code="deped",
        agency_name="Department of Education",
        dataset_slug="deped-mapaaralan-school-locations",
        dataset_name="DepEd MaPaaralan school locations — OSMPH 2019 release",
        source_url=(
            "https://raw.githubusercontent.com/OSMPH/OSMaPaaralan/master/data/2019/"
            "OSMaPaaralan_v2019-282-full.tsv"
        ),
        access_method="public_github_release",
        update_pattern="static_2019_snapshot",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=DEPED_MAPAARALAN_RIGHTS_BASIS,
        attribution_text=DEPED_MAPAARALAN_ATTRIBUTION,
        personal_data_status="institution_level_only",
        requested_publication_status=PUBLICATION_APPROVED,
        authority_level="community",
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "44,848 rows covering 44,846 unique six-digit DepEd school IDs; "
            "40,082 rows carry a WGS84 point inside the Philippine bounding box. "
            "The table is a 2019 snapshot, carries no sector, ownership, "
            "management, operational status or PSGC code, and still names "
            "schools that later closed, split or merged."
        ),
        minimum_acceptance_rate=0.85,
        minimum_acceptance_rows=35_000,
        note=(
            "OSMPH's cleaned copy of the DepEd MaPaaralan school points. The "
            "artifact SHA-256 is pinned, and the dataset is registered under the "
            "DepEd agency so exact six-digit IDs resolve to existing EBEIS "
            "facilities. Rows are link-only enrichment: they supply a missing "
            "point and never create, rename or reclassify a facility. DepEd's "
            "2013 permission letter for open release is preserved in the "
            "repository."
        ),
    ),
    "doh-nhfr": RealSource(
        key="doh-nhfr",
        agency_code="doh",
        agency_name="Department of Health",
        dataset_slug="doh-nhfr",
        dataset_name="DOH National Health Facility Registry",
        source_url="https://nhfr.doh.gov.ph/VActivefacilitiesList",
        access_method="public_workbook",
        update_pattern="monthly",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=DOH_NHFR_RIGHTS_BASIS,
        attribution_text=DOH_NHFR_ATTRIBUTION,
        personal_data_status="institution_level_only",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url="https://nhfr.doh.gov.ph/",
        minimum_acceptance_rate=0.999,
        minimum_acceptance_rows=44000,
        coverage_scope="NATIONAL",
        note=(
            "Official September 2026 registry export: 44,799 facilities with unique "
            "DOH codes. The official site returns an HTTP 403 Cloudflare challenge to "
            "automated clients; acquisition reads the preserved public copy of the "
            "same XLSX (SHA-256 "
            "470c967db52e90bf9d7018d0434d3166e1d17ed04714edcc7ceadb78bad82835) and "
            "rejects any checksum change. Rows are matched by exact DOH facility code "
            "and fill only missing profile values; they never rename an established "
            "facility or replace an established classification. Unmatched official "
            "rows create a new health facility. Registry presence is not proof of "
            "current operation. Contact, street/building address, and facility-head "
            "fields are discarded."
        ),
    ),
    "ched-heida": RealSource(
        key="ched-heida",
        agency_code="ched",
        agency_name="Commission on Higher Education",
        dataset_slug="ched-heida-hei-directory",
        dataset_name="CHED HEIDA Higher Education Institution Directory",
        source_url=CHED_HEIDA_DIRECTORY_URL,
        access_method="public_html_directory",
        update_pattern="irregular",
        rights=RIGHTS_PUBLICLY_AVAILABLE_VERIFIED,
        rights_basis=CHED_HEIDA_RIGHTS_BASIS,
        attribution_text=CHED_HEIDA_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=CHED_HEIDA_DIRECTORY_URL,
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "CHED's public HEI directory lists recognized higher-education institutions "
            "under each of the 18 regional offices. It does not state that every campus, "
            "satellite, extension site or institution is included, and it supplies no "
            "coordinates or PSGC codes. Ownership is classified only from the published "
            "institutional type; 'Others', 'CHED-Supervised Institution' and unrecognised "
            "types are published as unclassified records."
        ),
        note=(
            "Server-rendered public directory with region pages and 10-row pagination. "
            "The adapter retains only institutional name, CHED code, type, address and "
            "region; contact details and institutional-head names are discarded. "
            "Chartered state colleges/universities are classified as public educational "
            "institutions, local government colleges/universities as local-government "
            "facilities, and private institutions as private public-service providers. "
            "Directory presence is not proof of current operation or public access."
        ),
    ),
    "tesda-tvi": RealSource(
        key="tesda-tvi",
        agency_code="tesda",
        agency_name="Technical Education and Skills Development Authority",
        dataset_slug="tesda-tvi-directory",
        dataset_name="TESDA registered training institutions directory",
        source_url="https://www.tesda.gov.ph/TVI",
        access_method="public_html_directory",
        update_pattern="unknown",
        rights=RIGHTS_REVIEW_REQUIRED,
        rights_basis=OFFICIAL_BLOCKED_BASIS,
        requested_publication_status=PUBLICATION_BLOCKED,
        note="Public directory exists; no verified bulk export or reuse terms recorded.",
    ),
    "nlp": RealSource(
        key="nlp",
        agency_code="nlp",
        agency_name="National Library of the Philippines",
        dataset_slug="nlp-public-libraries",
        dataset_name="NLP Integrated Directory of Public Libraries",
        source_url=NLP_LIBRARIES_URL,
        access_method="public_pdf",
        update_pattern="annual",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=NLP_RIGHTS_BASIS,
        attribution_text=NLP_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=NLP_LIBRARIES_URL,
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "Nationwide directory of public libraries affiliated with the NLP Public "
            "Libraries Division as of December 2025. It is not a census of every library "
            "and excludes private and school libraries that are not affiliated."
        ),
        note=(
            "Source PDF is the December 2025 edition (220 pages, 1,752 rows). It supplies "
            "postal addresses but no coordinates or PSGC codes. Librarian contact fields "
            "are preserved in the raw release but not published."
        ),
    ),
    "national-museum": RealSource(
        key="national-museum",
        agency_code="nmp",
        agency_name="National Museum of the Philippines",
        dataset_slug="nmp-regional-area-site-museums",
        dataset_name="NMP regional, area and site museums directory",
        source_url=NATIONAL_MUSEUM_URL,
        access_method="public_html_directory",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=NATIONAL_MUSEUM_RIGHTS_BASIS,
        attribution_text=NATIONAL_MUSEUM_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=NATIONAL_MUSEUM_URL,
        coverage_scope="DIRECTORY_SUBSET",
        coverage_note=(
            "Directory of NMP-run regional, area and site museums outside Metro Manila. "
            "It is not a list of all museums in the Philippines."
        ),
        note=(
            "Directory cards link to official detail pages. Postal addresses are published "
            "where the detail page supplies them; the source supplies no coordinates."
        ),
    ),
    "wikipedia-campus": RealSource(
        key="wikipedia-campus",
        agency_code="wikipedia",
        agency_name="Wikipedia",
        dataset_slug="wikipedia-philippine-campuses",
        dataset_name="Wikipedia Philippine campus articles (curated)",
        source_url=WIKIPEDIA_CAMPUS_URL,
        access_method="public_api",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=WIKIPEDIA_CAMPUS_RIGHTS_BASIS,
        attribution_text=WIKIPEDIA_CAMPUS_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=WIKIPEDIA_CAMPUS_TERMS_URL,
        license_identifier="CC-BY-SA-4.0",
        authority_level="community",
        coverage_scope="DIRECTORY_SUBSET",
        coverage_note=(
            "Curated parent and degree-granting-unit articles for selected Philippine "
            "universities. It is not a census of campuses, colleges or buildings."
        ),
        note=(
            "The seed list is reviewed in code. Only article-level facts are published; "
            "prose extracts stay in the preserved artifact. The parent is linked to an "
            "existing CHED institution through an exact crosswalk, and crosswalked "
            "children enrich existing facilities instead of creating duplicates."
        ),
    ),
    "phlpost": RealSource(
        key="phlpost",
        agency_code="phlpost",
        agency_name="Philippine Postal Corporation",
        dataset_slug="phlpost-post-office-locator",
        dataset_name="PHLPost post-office locator",
        source_url=PHLPOST_URL,
        access_method="public_html_table",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=PHLPOST_RIGHTS_BASIS,
        attribution_text=("Philippine Postal Corporation — Post Office Locator"),
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=PHLPOST_URL,
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "Locator table of PHLPost offices and service counters. Completeness against "
            "the agency's full office network has not been established."
        ),
        note=(
            "Single HTML table with columns Provinces, Post Offices, Addresss and Services. "
            "Only factual locator fields are published with attribution; the publisher's "
            "copyright notice is recorded in the rights basis."
        ),
    ),
    "bir": RealSource(
        key="bir",
        agency_code="bir",
        agency_name="Bureau of Internal Revenue",
        dataset_slug="bir-revenue-district-offices",
        dataset_name="BIR Revenue Regions and Revenue District Offices",
        source_url=BIR_RAO_URL,
        access_method="public_scanned_pdf_local_ocr",
        update_pattern="issuance-based",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=BIR_RIGHTS_BASIS,
        attribution_text=BIR_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=BIR_RAO_URL,
        coverage_scope="NATIONAL_OFFICIAL_INVENTORY",
        coverage_note=(
            "RAO No. 006-2025 lists the Revenue Regions and Revenue District Offices "
            "of the Bureau of Internal Revenue. It is an office/jurisdiction list, "
            "not a street-address, coordinate or service-hours dataset."
        ),
        note=(
            "Official 4-page image-only PDF dated 9 December 2025. Local OCR recovered "
            "128 RDO rows and 19 revenue-region headings; raw OCR lines and confidence "
            "are retained with each record. No addresses or coordinates are inferred. "
            "The separate 523-page Citizen's Charter is not merged into this release."
        ),
    ),
    "dswd-crcf": RealSource(
        key="dswd-crcf",
        agency_code="dswd",
        agency_name="Department of Social Welfare and Development",
        dataset_slug="dswd-crcf-directory",
        dataset_name="DSWD Centers and Residential Care Facilities (CRCF) directory",
        source_url=DSWD_CRCF_URL,
        access_method="public_html_directory",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=DSWD_CRCF_RIGHTS_BASIS,
        attribution_text=DSWD_CRCF_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=DSWD_CRCF_URL,
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "Directory of DSWD-operated Centers and Residential Care Facilities. The "
            "page states 77 CRCFs but exposes 76 unique facility cards after exact "
            "desktop/mobile deduplication; the missing card is not invented."
        ),
        note=(
            "Elementor directory with desktop and mobile accordion layouts. 152 raw "
            "cards collapse to 76 unique facility cards by facility name and address. "
            "Cards supply a facility name, DSWD Field Office and postal address only; "
            "no coordinates, PSGC codes, walk-in access rules or operational status."
        ),
    ),
    "quezon-city": RealSource(
        key="quezon-city",
        agency_code="quezon-city",
        agency_name="Quezon City Government",
        dataset_slug="quezon-city-lgu-directory",
        dataset_name="Quezon City health-centre and barangay directories",
        source_url=QUEZON_CITY_DIRECTORY_URL,
        access_method="public_html_directory",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=QUEZON_CITY_RIGHTS_BASIS,
        attribution_text=QUEZON_CITY_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=QUEZON_CITY_DIRECTORY_URL,
        coverage_scope="SINGLE_LGU",
        coverage_note=(
            "Official Quezon City Government directories acquired on 16 November 2026: "
            "81 health-centre sitemap pages and 142 barangay directory pages. The release "
            "publishes 68 barangay health centres and the 40 barangay pages whose address "
            "link explicitly names a Barangay Hall. Remaining pages are retained in the "
            "private payload but are not converted into facilities. This is Quezon City "
            "coverage only; it is not a national or complete LGU inventory."
        ),
        note=(
            "Two server-rendered directories. Health pages supply name, WordPress health "
            "category, postal address and telephone; barangay pages supply an official "
            "address, contact fields, officials and schools. The adapter withholds phone, "
            "e-mail, social-media and personal-name fields; health-centre records have no "
            "coordinates. Barangay-hall coordinates come from Google Maps links embedded "
            "on the LGU page and are labelled map_geocoded. COVID-19 swab-testing pages, "
            "health administrative offices and barangay pages without a hall-labelled map "
            "place are excluded with warnings."
        ),
    ),
    "quezon-city-places": RealSource(
        key="quezon-city-places",
        agency_code="quezon-city",
        agency_name="Quezon City Government",
        dataset_slug="quezon-city-lgu-places",
        dataset_name="Quezon City Places to Visit directory (park and market subset)",
        source_url=QUEZON_CITY_PLACES_URL,
        access_method="public_html_directory",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=QUEZON_CITY_PLACES_RIGHTS_BASIS,
        attribution_text=QUEZON_CITY_PLACES_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=QUEZON_CITY_PLACES_URL,
        coverage_scope="SINGLE_LGU",
        coverage_note=(
            "Official Quezon City Places to Visit directory acquired on 16 November 2026. "
            "The public search endpoint advertises 65 place pages. This release publishes "
            "only Kamuning Market and four park/open-space pages; 23 Quezon City Public "
            "Library pages are already covered by the NLP public-library directory and "
            "are not re-ingested. Museum, church, commercial, campus and monument pages "
            "are excluded. This is Quezon City coverage only; it is not a national or "
            "complete LGU inventory."
        ),
        note=(
            "Server-rendered public place pages discovered through the site's public search "
            "endpoint. Pages supply a name, postal address, operating hours, admission-fee "
            "text and, on some pages, a Google Maps link. The adapter withholds telephone "
            "numbers, e-mail addresses, contact-person names and social-media links. "
            "Coordinates are labelled map_geocoded; presence in a visitor directory is not "
            "proof of current operation, ownership or service availability."
        ),
    ),
    "mandaluyong": RealSource(
        key="mandaluyong",
        agency_code="mandaluyong",
        agency_name="City Government of Mandaluyong",
        dataset_slug="mandaluyong-lgu-barangay-directory",
        dataset_name="Mandaluyong City Barangay Directory",
        source_url=MANDALUYONG_DIRECTORY_URL,
        access_method="public_html_table",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=MANDALUYONG_RIGHTS_BASIS,
        attribution_text=MANDALUYONG_ATTRIBUTION,
        personal_data_status="phone_and_chairperson_withheld_from_public_record",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=MANDALUYONG_DIRECTORY_URL,
        coverage_scope="SINGLE_LGU",
        coverage_note=(
            "Official Mandaluyong City barangay directory acquired on 16 November 2026. "
            "The page table lists all 27 barangays with district, published barangay "
            "code, office address, contact numbers, chairperson and an optional image. "
            "This is Mandaluyong City coverage only; it is not a national or complete "
            "LGU inventory. The directory supplies postal office addresses but no "
            "coordinates, office hours, walk-in access rules or current operating status."
        ),
        note=(
            "Server-rendered public table (28 rows including the header). The adapter "
            "publishes barangay name, district, published code and office address, and "
            "withholds telephone numbers and chairperson names. The source does not call "
            "the location a barangay hall, so records are modelled as barangay government "
            "offices rather than halls. The one address that explicitly names a covered "
            "court is modelled as a community facility with barangay-office and "
            "covered-court functions. No geocoding was performed."
        ),
    ),
    "cainta-health": RealSource(
        key="cainta-health",
        agency_code="cainta",
        agency_name="Municipality of Cainta",
        dataset_slug="cainta-lgu-health-centers",
        dataset_name="Cainta municipal health-centre directory",
        source_url=CAINTA_HEALTH_URL,
        access_method="public_html_directory",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=CAINTA_RIGHTS_BASIS,
        attribution_text=CAINTA_ATTRIBUTION,
        personal_data_status="no_personal_or_contact_fields_published",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=CAINTA_HEALTH_URL,
        coverage_scope="SINGLE_LGU",
        coverage_note=(
            "Official Cainta, Rizal health-services page and six RHU pages acquired on "
            "16 November 2026. The landing page states 28 health centres across seven "
            "barangays; the six RHU pages supply 28 explicitly labelled RHU/BHS records "
            "plus three unlabelled entries that are retained privately and excluded. "
            "This is Cainta coverage only; it is not a national or complete LGU "
            "inventory. The pages supply postal addresses but no coordinates, office "
            "hours, walk-in access rules or current operating status."
        ),
        note=(
            "Wix-rendered public pages. The adapter publishes only records explicitly "
            "labelled RHU or BHS, using RURAL_HEALTH_UNIT and BARANGAY_HEALTH_STATION "
            "subtypes. The unlabelled RHU 5 entries and the One Cainta satellite health "
            "station are preserved in the raw artifact and excluded. No geocoding was "
            "performed."
        ),
    ),
    "pasay-health": RealSource(
        key="pasay-health",
        agency_code="pasay",
        agency_name="Pasay City Government",
        dataset_slug="pasay-lgu-health-centers",
        dataset_name="Pasay City health-centre directory",
        source_url=PASAY_HEALTH_URL,
        access_method="public_html_directory",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=PASAY_RIGHTS_BASIS,
        attribution_text=PASAY_ATTRIBUTION,
        personal_data_status="telephone_numbers_withheld_from_public_record",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=PASAY_HEALTH_URL,
        coverage_scope="SINGLE_LGU",
        coverage_note=(
            "Official Pasay City health-care programme page acquired on 16 November 2026. "
            "The 'Mga Health Center ng Lungsod Pasay' section lists 13 city health centres "
            "and the Doña Marta Lying-In Clinic with printed postal addresses and some "
            "service labels. This is Pasay City coverage only; it is not a national or "
            "complete LGU inventory. The page supplies no coordinates, office hours, "
            "walk-in access rules or current operating status."
        ),
        note=(
            "Elementor-rendered public page. The adapter publishes the 13 health centres "
            "as OTHER_HEALTH_FACILITY because the source does not state RHU/BHS level, and "
            "the lying-in clinic as a separate CLINIC with co-location evidence. Telephone "
            "numbers are withheld and are not stored in the artifact. No geocoding was "
            "performed."
        ),
    ),
    "nmis-naris": RealSource(
        key="nmis-naris",
        agency_code="nmis",
        agency_name="National Meat Inspection Service",
        dataset_slug="nmis-naris-accredited-meat-establishments",
        dataset_name="NMIS NARIS accredited meat establishments",
        source_url=NMIS_NARIS_URL,
        access_method="public_html_directory",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=NMIS_NARIS_RIGHTS_BASIS,
        attribution_text=NMIS_NARIS_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=NMIS_NARIS_URL,
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "NARIS accredited-establishment list as rendered on 15 November 2026. The "
            "page reports 362 rows but exposes 357 unique LTO numbers after grouping "
            "five duplicate rows; completeness against all NMIS-issued LTOs and LTO "
            "validity dates are not stated."
        ),
        note=(
            "Server-rendered page with a 362-entry ltoLocations JSON array. Fields are "
            "company name, LTO number, establishment type, address parts and optional "
            "cached address geocode. No validity dates or operating status. 17 "
            "municipal-named establishments are classified as local-government operated "
            "from the source name; all other LTO holders remain private providers. The "
            "live endpoint returned a WAF challenge or TLS failure on 15 November 2026 "
            "recheck; the preserved public artifact is the release of record."
        ),
    ),
    "ppa": RealSource(
        key="ppa",
        agency_code="ppa",
        agency_name="Philippine Ports Authority",
        dataset_slug="ppa-port-list",
        dataset_name="PPA List of Ports Covered in PPA Statistics",
        source_url=PPA_PORT_LIST_URL,
        access_method="public_pdf",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=PPA_RIGHTS_BASIS,
        attribution_text=PPA_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=PPA_PORT_LIST_URL,
        coverage_scope="DIRECTORY_SUBSET",
        coverage_note=(
            "PPA's published statistics list of ports under its Port Management Offices, "
            "other government ports and the separate private-port list. It is not a "
            "census of every port, terminal, berth or landing place in the Philippines, "
            "and it supplies no coordinates or public-access rules."
        ),
        note=(
            "22-page PDF retrieved 15 November 2026. 574 source rows: 54 base ports, 94 "
            "TMO/OTP entries, 155 other government ports and 271 private ports. RORO and "
            "NON-RORO marks are preserved; blank marks remain unknown rather than false. "
            "The separate MICT note outside the tables is retained as evidence and not "
            "ingested because its hierarchy and ownership are not stated."
        ),
    ),
    "dti-negosyo": RealSource(
        key="dti-negosyo",
        agency_code="dti",
        agency_name="Department of Trade and Industry",
        dataset_slug="dti-negosyo-centers",
        dataset_name="DTI Negosyo Center directory",
        source_url=DTI_NEGOSYO_FINDER_URL,
        access_method="public_json_api",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=DTI_NEGOSYO_RIGHTS_BASIS,
        attribution_text=DTI_NEGOSYO_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=DTI_NEGOSYO_TERMS_URL,
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "The DTI Negosyo Center finder returned 1,427 active center records across "
            "all 17 regions on 15 November 2026. The finder does not state that the list "
            "is a complete census, does not identify each center's owner/operator/host, "
            "and supplies no coordinates, PSGC codes, hours or public-access conditions. "
            "Presence in the directory is not proof of current operation."
        ),
        note=(
            "Two unauthenticated public JSON endpoints back the finder: regions-overview "
            "and by-region. Records contain center name, postal address, region/province/"
            "city labels, optional institutional phone/email and an is_active flag. The "
            "adapter stores each center as a government facility unit under the DTI "
            "business-advisory programme with unspecified ownership/operator; it does not "
            "classify a host city hall, SUC or other premises. Contact fields stay in the "
            "private raw artifact and out of the public record."
        ),
    ),
    "sss-branches": RealSource(
        key="sss-branches",
        agency_code="sss",
        agency_name="Social Security System",
        dataset_slug="sss-branch-locator",
        dataset_name="SSS Branch Locator",
        source_url=SSS_BRANCH_LOCATOR_URL,
        access_method="public_json_api",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=SSS_RIGHTS_BASIS,
        attribution_text=SSS_ATTRIBUTION,
        personal_data_status="contact_person_email_and_phone_withheld_from_public_record",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=SSS_BRANCH_LOCATOR_URL,
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "The official SSS branch locator returned 323 branch records across the "
            "National Capital Region, Luzon, Visayas, Mindanao and Foreign region groups "
            "on 15 November 2026. The locator does not state that every service desk, "
            "partner counter or extension office is listed, and supplies no coordinates, "
            "PSGC codes, office hours or current operating status."
        ),
        note=(
            "Three unauthenticated JSON endpoints back the public locator: region list, "
            "per-region branch list and per-branch details. The list carries null address "
            "fields, so each branch detail was fetched. Branch name, postal address and "
            "region are published; contact-person, e-mail and telephone/fax strings stay "
            "in the private raw artifact. Branches are classified as GOCC government "
            "service facilities, not as private providers."
        ),
    ),
    "pagasa-aws": RealSource(
        key="pagasa-aws",
        agency_code="pagasa",
        agency_name="Philippine Atmospheric, Geophysical and Astronomical Services Administration",
        dataset_slug="pagasa-automated-weather-stations",
        dataset_name="PAGASA Automated Weather Station network",
        source_url=PAGASA_AWS_URL,
        access_method="public_html_table",
        update_pattern="live",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=PAGASA_AWS_RIGHTS_BASIS,
        attribution_text=PAGASA_AWS_ATTRIBUTION,
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=PAGASA_AWS_URL,
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "The live PAGASA AWS page listed 113 station rows on 15 November 2026. The "
            "page is an operational display, not a dated station inventory, and does not "
            "state that every AWS or synoptic station is present. It supplies no "
            "coordinates, PSGC codes, commissioning dates or access rules."
        ),
        note=(
            "The AWS table mixes automated weather stations and synoptic stations and "
            "carries live readings plus a per-station last-updated value. Only station "
            "identity (site ID, site name, source last-updated) is published; readings "
            "stay in the private dated artifact and are not presented as current weather. "
            "Stations are classified as national-government environmental monitoring "
            "facilities operated by PAGASA."
        ),
    ),
    "nbi-offices": RealSource(
        key="nbi-offices",
        agency_code="nbi",
        agency_name="National Bureau of Investigation",
        dataset_slug="nbi-regional-district-offices",
        dataset_name="NBI Regional and District Offices",
        source_url=NBI_OFFICES_URL,
        access_method="public_html_directory",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=NBI_RIGHTS_BASIS,
        attribution_text=NBI_ATTRIBUTION,
        personal_data_status="personal_names_phone_and_email_withheld_from_public_record",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url=NBI_OFFICES_URL,
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "The official page listed 52 regional/district office records on 15 November "
            "2026, 43 of which carried an embedded map frame. It is a directory of "
            "regional and district offices, not every clearance center, satellite desk or "
            "service point, and it supplies no office hours or current operating status."
        ),
        note=(
            "Office name, region, postal location and map-embed coordinates are published. "
            "Map coordinates are extracted from the official page's Google Maps iframes "
            "and labelled 'map_geocoded'; they are not field-verified. Regional director/"
            "agent-in-charge names, telephone numbers and protected e-mail values remain "
            "in the private raw artifact."
        ),
    ),
    "nha-doh-hf": RealSource(
        key="nha-doh-hf",
        agency_code="nha",
        agency_name="National Housing Authority",
        dataset_slug="nha-doh-health-facilities",
        dataset_name="NHA GeoServer — DOH health facility layer (partial NHFR alternate)",
        source_url=NHA_DOH_HF_URL,
        access_method="public_wfs",
        update_pattern="irregular",
        rights=RIGHTS_PUBLICLY_AVAILABLE_VERIFIED,
        rights_basis=NHA_RIGHTS_BASIS,
        attribution_text=NHA_ATTRIBUTION,
        personal_data_status="institutional_fields_only",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url="https://nha.gov.ph/",
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "The public WFS layer returned 31,016 health-facility features on 16 November "
            "2026: barangay health stations, rural health units, birthing homes, hospitals, "
            "infirmaries, laboratories, drug-treatment centres and blood centres. It is an "
            "official alternate route for the blocked DOH NHFR, but it is a partial layer "
            "with no stated release date, completeness note or operating-status field."
        ),
        note=(
            "Preserves the source facility code, name, type, ownership label, PSGC labels "
            "and codes, coordinates and prec_latlo flag. The layer uses the older ARMM PSGC "
            "series for the Bangsamoro region; codes are not remapped to current BARMM "
            "codes. Presence is registry evidence only and does not prove an operating "
            "status or building-level precision."
        ),
    ),
    "nha-housing-projects": RealSource(
        key="nha-housing-projects",
        agency_code="nha",
        agency_name="National Housing Authority",
        dataset_slug="nha-housing-project-locations",
        dataset_name="NHA GeoServer — housing project locations",
        source_url=NHA_PROJECT_URL,
        access_method="public_wfs",
        update_pattern="irregular",
        rights=RIGHTS_PUBLICLY_AVAILABLE_VERIFIED,
        rights_basis=NHA_RIGHTS_BASIS,
        attribution_text=(
            "National Housing Authority — NHA_PH GeoServer, 'NHA_Project_Loc' layer "
            "(accessed 16 November 2026)"
        ),
        personal_data_status="institutional_fields_only",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url="https://nha.gov.ph/",
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "The public WFS layer returned 946 project-location features on 16 November "
            "2026. These are NHA project sites, not operating facilities; the layer does "
            "not state completion, occupancy or current status and carries NHA place "
            "labels rather than standard PSGC codes."
        ),
        note=(
            "Preserves project code, name, class, office/place labels, unit count and "
            "developer where supplied. No PSGC code, occupancy or operational status is "
            "inferred. Point geometry is labelled as the source project location."
        ),
    ),
    "nha-landholdings": RealSource(
        key="nha-landholdings",
        agency_code="nha",
        agency_name="National Housing Authority",
        dataset_slug="nha-landholdings",
        dataset_name="NHA GeoServer — landholdings",
        source_url=NHA_LANDHOLDINGS_URL,
        access_method="public_wfs",
        update_pattern="irregular",
        rights=RIGHTS_PUBLICLY_AVAILABLE_VERIFIED,
        rights_basis=NHA_RIGHTS_BASIS,
        attribution_text=(
            "National Housing Authority — NHA_PH GeoServer, 'NHA LANDHOLDINGS' layer "
            "(accessed 16 November 2026)"
        ),
        personal_data_status="institutional_fields_only",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url="https://nha.gov.ph/",
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "The public WFS layer returned 169 property features on 16 November 2026 "
            "(160 with point geometry). These are NHA landholdings, not facilities; no "
            "occupancy, tenancy or operating status is published."
        ),
        note=(
            "Preserves property name, layer/classification, region label, source area in "
            "square metres and location text. Area values are not recalculated."
        ),
    ),
    "doe-power-luzon": RealSource(
        key="doe-power-luzon",
        agency_code="doe",
        agency_name="Department of Energy",
        dataset_slug="doe-power-plants-luzon",
        dataset_name="DOE List of Existing Power Plants — Luzon grid (September 2026)",
        source_url=(
            "https://d24qbtp4vooyzi.cloudfront.net/api/media/file/"
            "DOE-EPIMB_LoEPP%20as%20of%20September%202026_Luzon%20Grid.pdf"
            "?prefix=dev%2Fmedia"
        ),
        access_method="public_pdf",
        update_pattern="monthly/quarterly",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=DOE_LOEPP_RIGHTS_BASIS,
        attribution_text=DOE_LOEPP_ATTRIBUTION,
        personal_data_status="institutional_fields_only",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url="https://doe.gov.ph/",
        coverage_scope="REGIONAL",
        coverage_note=(
            "The Luzon-grid list covers existing grid-connected power plants in the "
            "Luzon grid as of 30 September 2026. It is a generation-facility list, not "
            "a complete energy-infrastructure register, and supplies no coordinates."
        ),
        note=(
            "Preserves DOE facility code, official name, resource/technology, "
            "connection, installed/dependable capacity, unit count, place labels, "
            "operator/owner/IPPA, owner type, contract type and commissioning date. "
            "Unit rows are preserved separately; blanks are not back-filled."
        ),
    ),
    "doe-power-visayas": RealSource(
        key="doe-power-visayas",
        agency_code="doe",
        agency_name="Department of Energy",
        dataset_slug="doe-power-plants-visayas",
        dataset_name="DOE List of Existing Power Plants — Visayas grid (September 2026)",
        source_url=(
            "https://d24qbtp4vooyzi.cloudfront.net/api/media/file/"
            "DOE-EPIMB_LoEPP%20as%20of%20September%202026_Visayas%20Grid.pdf"
            "?prefix=dev%2Fmedia"
        ),
        access_method="public_pdf",
        update_pattern="monthly/quarterly",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=DOE_LOEPP_RIGHTS_BASIS,
        attribution_text=DOE_LOEPP_ATTRIBUTION,
        personal_data_status="institutional_fields_only",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url="https://doe.gov.ph/",
        coverage_scope="REGIONAL",
        coverage_note=(
            "The Visayas-grid list covers existing grid-connected power plants in the "
            "Visayas grid as of 30 September 2026. It supplies no coordinates."
        ),
        note=(
            "Preserves the DOE coding, source labels, capacities, place labels and "
            "operator/owner evidence; no legal-ownership or operating-status inference."
        ),
    ),
    "doe-power-mindanao": RealSource(
        key="doe-power-mindanao",
        agency_code="doe",
        agency_name="Department of Energy",
        dataset_slug="doe-power-plants-mindanao",
        dataset_name="DOE List of Existing Power Plants — Mindanao grid (September 2026)",
        source_url=(
            "https://d24qbtp4vooyzi.cloudfront.net/api/media/file/"
            "DOE-EPIMB_LoEPP%20as%20of%20September%202026_Mindanao%20Grid.pdf"
            "?prefix=dev%2Fmedia"
        ),
        access_method="public_pdf",
        update_pattern="monthly/quarterly",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=DOE_LOEPP_RIGHTS_BASIS,
        attribution_text=DOE_LOEPP_ATTRIBUTION,
        personal_data_status="institutional_fields_only",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url="https://doe.gov.ph/",
        coverage_scope="REGIONAL",
        coverage_note=(
            "The Mindanao-grid list covers existing grid-connected power plants in the "
            "Mindanao grid as of 30 September 2026. It supplies no coordinates."
        ),
        note=(
            "Preserves the DOE coding, source labels, capacities, place labels and "
            "operator/owner evidence; no legal-ownership or operating-status inference."
        ),
    ),
    "doe-power-offgrid": RealSource(
        key="doe-power-offgrid",
        agency_code="doe",
        agency_name="Department of Energy",
        dataset_slug="doe-power-plants-offgrid",
        dataset_name="DOE List of Existing Power Plants — off-grid (April 2026)",
        source_url=(
            "https://d24qbtp4vooyzi.cloudfront.net/api/media/file/"
            "List%20of%20Existing%20Power%20Plants%20Off-Grid%20as%20of%2030%20April%202026.pdf"
            "?prefix=dev%2Fmedia"
        ),
        access_method="public_pdf",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=DOE_LOEPP_RIGHTS_BASIS,
        attribution_text=DOE_LOEPP_ATTRIBUTION,
        personal_data_status="institutional_fields_only",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url="https://doe.gov.ph/",
        coverage_scope="NATIONAL_PARTIAL",
        coverage_note=(
            "The off-grid list covers existing off-grid power plants in Luzon, Visayas "
            "and Mindanao as of 30 April 2026. It is not a complete electrification or "
            "microgrid register and supplies no coordinates."
        ),
        note=(
            "Preserves facility name, subtype, installed/dependable capacity, place and "
            "region labels, operator, owner type, operating hours and commissioning "
            "date. Off-grid rows have no official-name or unit-count column."
        ),
    ),
    "lrta-stations": RealSource(
        key="lrta-stations",
        agency_code="lrta",
        agency_name="Light Rail Transit Authority",
        dataset_slug="lrta-lrt-stations",
        dataset_name="LRTA Line 1 and Line 2 station distances (derived station list)",
        source_url=LRTA_DISTANCE_URL,
        access_method="public_html_directory",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=LRTA_RIGHTS_BASIS,
        attribution_text=LRTA_ATTRIBUTION,
        personal_data_status="institutional_fields_only",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url="https://www.lrta.gov.ph/website-privacy-policy/",
        coverage_scope="SELECTED_LGUS",
        coverage_note=(
            "Covers the Line 1 and Line 2 stations named in the official interval table "
            "(Metro Manila). The page is not a complete LRT inventory, is not dated as a "
            "station list, and supplies no coordinates, addresses or operating status."
        ),
        note=(
            "The page lists station pairs and interval distances. Unique station names are "
            "derived from the intervals and labelled as derived; no coordinate or "
            "opening-status claim is made."
        ),
    ),
    "mrt3-stations": RealSource(
        key="mrt3-stations",
        agency_code="dotr",
        agency_name="Department of Transportation — MRT-3",
        dataset_slug="mrt3-stations",
        dataset_name="MRT-3 station directory (official station page)",
        source_url=MRT3_STATIONS_URL,
        access_method="public_html_directory",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=MRT3_RIGHTS_BASIS,
        attribution_text=MRT3_ATTRIBUTION,
        personal_data_status="institutional_fields_only",
        requested_publication_status=PUBLICATION_APPROVED,
        coverage_scope="SELECTED_LGUS",
        coverage_note=(
            "Covers the 13 station names listed on the MRT-3 site along EDSA in Metro "
            "Manila. The page is not a dated station inventory, carries older station "
            "labels, and supplies no coordinates, addresses or operating status."
        ),
        note=(
            "Station names are preserved verbatim. The page is an older public "
            "information page; no current-name crosswalk, coordinate or operating-status "
            "claim is made."
        ),
    ),
    "bucor-oppf": RealSource(
        key="bucor-oppf",
        agency_code="bucor",
        agency_name="Bureau of Corrections",
        dataset_slug="bucor-oppf-facilities",
        dataset_name="Bureau of Corrections — OPPF operating prison and penal facilities",
        source_url=BUCOR_OPPF_URL,
        access_method="public_html_directory",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=BUCOR_RIGHTS_BASIS,
        attribution_text=BUCOR_ATTRIBUTION,
        personal_data_status="institutional_fields_only",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url="https://bucor.gov.ph/",
        coverage_scope="DIRECTORY_SUBSET",
        coverage_note=(
            "The OPPF page lists seven BuCor operating prison and penal facilities with "
            "links to one detail page each. It is not a national corrections register: "
            "BJMP, provincial and sub-provincial jails are separate custodians."
        ),
        note=(
            "Only the facility name and official detail-page link are published. No "
            "address, coordinate, capacity, population, operating status or security "
            "information is present or inferred."
        ),
    ),
    "prc-offices": RealSource(
        key="prc-offices",
        agency_code="prc",
        agency_name="Professional Regulation Commission",
        dataset_slug="prc-regional-offices",
        dataset_name="PRC regional offices (official office locator)",
        source_url=PRC_LOCATOR_URL,
        access_method="public_html_directory",
        update_pattern="irregular",
        rights=RIGHTS_APPROVED_ATTRIBUTION,
        rights_basis=PRC_RIGHTS_BASIS,
        attribution_text=PRC_ATTRIBUTION,
        personal_data_status="institutional_fields_only",
        requested_publication_status=PUBLICATION_APPROVED,
        terms_url="https://www.prc.gov.ph/",
        coverage_scope="REGIONAL",
        coverage_note=(
            "The official locator page enumerates PRC regional offices with embedded "
            "map pins and short address labels. It is not a complete inventory of "
            "satellite, mall-based or host-agency service counters."
        ),
        note=(
            "Publishes office name, address label and embedded map-pin coordinates. "
            "Coordinates are labelled map_geocoded, not survey-grade GPS. No PSGC "
            "code, building ownership, office hours or operating status is inferred."
        ),
    ),
}


# Public, concise descriptions for every registered source. Each line is a
# summary of the registry's own coverage note, acquisition note, and rights
# decision — not a claim of completeness or current operating status.
SOURCE_DESCRIPTIONS: dict[str, str] = {
    "psa-psgc": (
        "Official PSA Philippine Standard Geographic Code workbook. The official file "
        "blocks automated clients, so it has no public release in this catalogue."
    ),
    "bettergov-psgc": (
        "Supplementary Q2 2024 PSGC mirror from BetterGov.PH's classification API. Codes "
        "are preserved as strings; this is not the latest official PSA workbook."
    ),
    "bettergov-population": (
        "Saved PSA 2024 Census population snapshots from BetterGov.PH's Data Explorer, "
        "released one region at a time. Counts are persons or households, not facility "
        "attributes."
    ),
    "philhealth": (
        "PhilHealth accredited healthcare facility catalogues, acquired one provider-"
        "category PDF at a time."
    ),
    "philhealth-offices": (
        "PhilHealth's Directory of Offices: regional and branch offices, LHIOs, satellite "
        "offices and service counters, with postal addresses but no coordinates or hours."
    ),
    "osm-health": (
        "Crowd-sourced OpenStreetMap health features from the HOT Philippines extract. "
        "Points are map geocodes and operating status is unknown."
    ),
    "osm-education": (
        "Crowd-sourced OpenStreetMap education features from the HOT Philippines extract. "
        "This is not an official DepEd list and operating status is unknown."
    ),
    "osm-points-of-interest": (
        "Named public-service features from the HOT OpenStreetMap points-of-interest "
        "extract, including civic, emergency, library and transport tags. Coverage is "
        "crowd-sourced and completeness is unknown."
    ),
    "osm-pbf-facilities": (
        "Filtered facility features from a Geofabrik Philippines OpenStreetMap snapshot. "
        "A partial, crowd-sourced alternate where official registers are blocked."
    ),
    "osm-airports": (
        "Named aerodromes, helipads and airport terminals from the HOT OpenStreetMap "
        "extract. This is not an official aerodrome register."
    ),
    "osm-sea-ports": (
        "Named ferry terminals and port or harbour features from the HOT OpenStreetMap "
        "extract. This is not a port census."
    ),
    "osm-railways": (
        "Named railway stations and halts from the HOT OpenStreetMap extract. This is not "
        "an official rail inventory."
    ),
    "deped-ebeis": (
        "DepEd EBEIS school masterlist result set for the National Capital Region. Only "
        "institution-level fields are published; school-head names stay private."
    ),
    "deped-masterlist-2020": (
        "DepEd Masterlist of Schools, SY 2020-2021: 60,924 rows used to fill missing "
        "school classification fields. The preserved copy replaces the official URL, "
        "which blocks automated clients."
    ),
    "deped-masterlist-2020-detail": (
        "CC BY 4.0 CSV transcription of the SY 2020-2021 DepEd Masterlist with division, "
        "district and offering detail clipped from the PDF; matched by exact school ID."
    ),
    "deped-machine-ready": (
        "DepEd Machine-Ready Files. The official download flow is not automated and the "
        "terms review was not completed."
    ),
    "deped-bukas-enrollment": (
        "School-level SY 2024-2025 enrollment by grade, strand and sex for 60,129 DepEd "
        "schools. Enrollment counts stay in the preserved raw release; registry presence "
        "is not proof of current operation."
    ),
    "deped-shs-arcgis": (
        "Points for 7,886 DepEd senior high schools from the CHED GIS layer. They enrich "
        "existing EBEIS records by exact school ID, with no PSGC or building-level point."
    ),
    "deped-mapaaralan": (
        "2019 OSMPH snapshot of DepEd MaPaaralan school points. It supplies missing points "
        "to existing records by exact school ID and is not a current school inventory."
    ),
    "doh-nhfr": (
        "DOH National Health Facility Registry export matched by exact DOH code. A "
        "preserved public copy replaces the official site, which blocks automated "
        "clients; registry presence is not proof of current operation."
    ),
    "ched-heida": (
        "CHED HEIDA directory of recognized higher-education institutions by regional "
        "office. Institutional fields only, with no coordinates, PSGC codes or "
        "completeness claim."
    ),
    "tesda-tvi": (
        "TESDA registered training institutions directory. No verified bulk export or "
        "reuse terms are recorded."
    ),
    "nlp": (
        "NLP directory of affiliated public libraries as of December 2025. Postal "
        "addresses only, with no coordinates or PSGC codes; it is not a census of all "
        "libraries."
    ),
    "national-museum": (
        "Directory of National Museum regional, area and site museums outside Metro "
        "Manila. It is not a list of all museums in the Philippines."
    ),
    "wikipedia-campus": (
        "Curated Wikipedia articles for selected Philippine university campuses and "
        "their degree-granting units. Article-level coordinates and exact parent "
        "crosswalks are published; Wikipedia is community-edited and is not an official "
        "registry or a surveyed building inventory."
    ),
    "phlpost": (
        "PHLPost locator table of post offices and service counters. Completeness against "
        "the agency's full office network has not been established."
    ),
    "bir": (
        "BIR Revenue Administrative Order 006-2025 list of revenue regions and revenue "
        "district offices. An office and jurisdiction list with no addresses or "
        "coordinates."
    ),
    "dswd-crcf": (
        "DSWD-operated Centers and Residential Care Facilities directory. The page "
        "claims 77 centres but exposes 76 unique cards, with names, field offices and "
        "postal addresses only."
    ),
    "quezon-city": (
        "Quezon City health-centre and barangay directories: 68 barangay health centres "
        "and 40 barangay halls with published addresses. Coverage is one city, not a "
        "national inventory."
    ),
    "quezon-city-places": (
        "Quezon City Places to Visit subset covering Kamuning Market and four parks or "
        "open spaces. It is not a complete LGU or national visitor directory."
    ),
    "mandaluyong": (
        "All 27 barangays in the Mandaluyong City directory with district, published code "
        "and office address. No coordinates or operating-status claims are made."
    ),
    "cainta-health": (
        "Cainta, Rizal health directory: 28 RHU and BHS records from the published pages. "
        "Unlabelled entries stay private and no coordinates are inferred."
    ),
    "pasay-health": (
        "Pasay City health programme list of 13 city health centres and one lying-in "
        "clinic with printed postal addresses. No coordinates, hours or operating status "
        "are published."
    ),
    "nmis-naris": (
        "NMIS NARIS list of accredited meat establishments with LTO numbers and addresses. "
        "Duplicate rows are grouped and no validity dates are published."
    ),
    "ppa": (
        "PPA statistics list of ports under its Port Management Offices, other government "
        "ports and private ports. It is not a census of every port, terminal or berth."
    ),
    "dti-negosyo": (
        "DTI Negosyo Center finder records: 1,427 active centres across 17 regions with "
        "addresses and region labels. No coordinates or completeness claim is made."
    ),
    "sss-branches": (
        "SSS branch locator records across five region groups with branch names and "
        "postal addresses. No coordinates, hours or current operating status are given."
    ),
    "pagasa-aws": (
        "PAGASA automated weather and synoptic station identities from the live table. "
        "Readings stay in the private artifact and are not presented as current weather."
    ),
    "nbi-offices": (
        "NBI regional and district office directory with map-geocoded pins from the "
        "official page. It is not every clearance centre or service point."
    ),
    "nha-doh-hf": (
        "NHA GeoServer health-facility layer with 31,016 features. A partial alternate to "
        "the blocked DOH NHFR, with no release date, completeness note or operating-status "
        "field."
    ),
    "nha-housing-projects": (
        "NHA GeoServer housing project locations (946 features). These are project sites, "
        "not operating facilities, with no completion or occupancy status."
    ),
    "nha-landholdings": (
        "NHA GeoServer landholdings (169 features). Property records, not facilities, "
        "with recorded area and location text."
    ),
    "doe-power-luzon": (
        "Existing grid-connected power plants in the Luzon grid as of 30 September 2026, "
        "with capacities and operator evidence. No coordinates are supplied."
    ),
    "doe-power-visayas": (
        "Existing grid-connected power plants in the Visayas grid as of 30 September "
        "2026, with source capacities and operator evidence. No coordinates are supplied."
    ),
    "doe-power-mindanao": (
        "Existing grid-connected power plants in the Mindanao grid as of 30 September "
        "2026, with source capacities and operator evidence. No coordinates are supplied."
    ),
    "doe-power-offgrid": (
        "Existing off-grid power plants in Luzon, Visayas and Mindanao as of 30 April "
        "2026. It is not a complete electrification register and has no coordinates."
    ),
    "lrta-stations": (
        "Line 1 and Line 2 station names derived from LRTA's official interval-distance "
        "table in Metro Manila. No coordinates, addresses or operating status."
    ),
    "mrt3-stations": (
        "The 13 MRT-3 station names published on the official EDSA station page. An older "
        "page with no coordinates, addresses or operating status."
    ),
    "bucor-oppf": (
        "BuCor OPPF page listing seven operating prison and penal facilities with "
        "official detail links. It is not a national corrections register."
    ),
    "prc-offices": (
        "PRC regional office locator with short addresses and map-geocoded pins. It is "
        "not a complete inventory of satellite or service counters."
    ),
}


CURATED_AGENCY_CODE = "curated"
CURATED_AGENCY_NAME = "PhilFacilities maintainers"
CURATED_SOURCE_URL = "https://github.com/marrrkkk/philfacilities/tree/main/data/curated"
CURATED_RIGHTS_BASIS = (
    "Internal review record. Evidence URLs and short quotes only; no source page is "
    "republished. The correction changes a canonical value, not the source's value."
)
CURATED_ATTRIBUTION = "PhilFacilities maintainers — curated review record"

# Curated datasets are project-owned review inputs, not acquisition routes. They
# deliberately stay out of ``REAL_SOURCES`` so ``source run`` never tries to
# download them; the curated applier creates the agency/dataset/release instead.
CURATED_SOURCES: dict[str, RealSource] = {
    key: RealSource(
        key=key,
        agency_code=CURATED_AGENCY_CODE,
        agency_name=CURATED_AGENCY_NAME,
        dataset_slug=key,
        dataset_name=name,
        source_url=CURATED_SOURCE_URL,
        access_method="curated_manifest",
        update_pattern="on reviewed correction",
        rights=RIGHTS_APPROVED_PUBLIC,
        rights_basis=CURATED_RIGHTS_BASIS,
        attribution_text=CURATED_ATTRIBUTION,
        personal_data_status="no_personal_data",
        requested_publication_status=PUBLICATION_APPROVED,
        authority_level="curated",
        coverage_scope="DIRECTORY_SUBSET",
        coverage_note=(
            "A reviewed subset of fields or facilities. Not a census and not a claim that "
            "every facility of this kind has been reviewed."
        ),
        terms_url=CURATED_SOURCE_URL,
        description=description,
    )
    for key, name, description in (
        (
            "curated-corrections",
            "Curated field corrections",
            "Reviewed, evidence-backed corrections to canonical facility fields.",
        ),
        (
            "curated-identity",
            "Curated identity decisions",
            "Reviewed merge and identity decisions between exact source references.",
        ),
        (
            "curated-campuses",
            "Curated campus manifests",
            "Reviewed campus parent/child manifests that link existing facilities by exact "
            "source reference.",
        ),
    )
}


def source_spec(source: RealSource, **overrides: Any) -> ReleaseSpec:
    """Build a release specification with the registry's rights metadata."""

    values: dict[str, Any] = {
        "agency_code": source.agency_code,
        "agency_name": source.agency_name,
        "dataset_slug": source.dataset_slug,
        "dataset_name": source.dataset_name,
        "description": source.description or SOURCE_DESCRIPTIONS.get(source.key),
        "release_label": "",
        "filename": "",
        "content": b"",
        "source_url": source.source_url,
        "terms_url": source.terms_url,
        "redistribution_status": source.rights,
        "rights_basis": source.rights_basis,
        "attribution_text": source.attribution_text,
        "personal_data_status": source.personal_data_status,
        "requested_publication_status": source.requested_publication_status,
        "access_method": source.access_method,
        "update_pattern": source.update_pattern,
        "license_identifier": source.license_identifier,
        "authority_level": source.authority_level,
        "coverage_scope": source.coverage_scope,
        "coverage_note": source.coverage_note,
        "notes": source.note,
        "minimum_acceptance_rate": source.minimum_acceptance_rate,
        "minimum_acceptance_rows": source.minimum_acceptance_rows,
    }
    values.update(overrides)
    return ReleaseSpec(**values)
