import { loadFont } from "@remotion/fonts";
import { staticFile } from "remotion";

export const FONT = "Montserrat";

export const fontsLoaded = Promise.all(
  ["500", "700", "800"].map((weight) =>
    loadFont({
      family: FONT,
      url: staticFile(`fonts/montserrat-latin-${weight}-normal.woff2`),
      weight,
    }),
  ),
);

export const COLORS = {
  fond: "#0B1E3F",
  fondClair: "#13305F",
  orange: "#F28C28",
  bleu: "#3FA9F5",
  blanc: "#FFFFFF",
  gris: "#C9D6EA",
};

// Durées (en images, 30 i/s)
export const FPS = 30;
export const INTRO = 105; // 3,5 s
export const POINT = 105; // 3,5 s par point
export const OUTRO = 135; // 4,5 s
export const TRANSITION = 15;

export const totalDuration = (nbPoints: number) =>
  INTRO + nbPoints * POINT + OUTRO - (nbPoints + 1) * TRANSITION;
