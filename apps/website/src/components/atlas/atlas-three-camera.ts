import { projectLngLat } from "./atlas-three-geometry";

export type CameraGoal = {
  target: [number, number, number];
  position: [number, number, number];
};

export function cameraGoal(
  box: [number, number, number, number],
  width: number,
  height: number,
  fovDegrees: number,
): CameraGoal {
  const [west, south, east, north] = box;
  const start = projectLngLat(west, south);
  const end = projectLngLat(east, north);
  const centerX = (start.x + end.x) / 2;
  const centerY = (start.y + end.y) / 2;
  const spanX = Math.abs(end.x - start.x);
  const spanY = Math.abs(end.y - start.y);
  const aspect = width / height;
  const fov = (fovDegrees * Math.PI) / 180;
  const distance =
    1.25 *
      Math.max(
        spanY / 2 / Math.tan(fov / 2),
        (spanX / 2 / Math.tan(fov / 2) / aspect) * (width > 900 ? 1.65 : 1.15),
      ) +
    0.05;
  // The panels sit on both sides of the atlas, so shift the camera by a
  // fraction of the visible world width instead of by a fixed map distance.
  const shift = width > 900 ? 0.11 * distance * Math.tan(fov / 2) * aspect : 0;
  return {
    target: [centerX + shift, centerY, 0],
    position: [
      centerX + shift,
      centerY - 0.40776045305957015 * distance,
      0.9130889403123083 * distance,
    ],
  };
}
