import React from "react";
import { AbsoluteFill, interpolate, Easing } from "remotion";

type Perso = {
  children?: React.ReactNode;
  presentationProgress: number;
  presentationDirection: "entering" | "exiting";
  presentationStyle?: React.CSSProperties;
};

const CLOTURE = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const DOUCE = Easing.bezier(0.65, 0, 0.35, 1);

/** Zoom continu : la scène entrante grossit de 0.88 à 1 pendant que la sortante s'éloigne. */
export const ZoomContinu: React.FC<Perso> = ({ children, presentationProgress, presentationDirection }) => {
  const p = interpolate(presentationProgress, [0, 1], [0, 1], { ...CLOTURE, easing: DOUCE });
  const sortant = presentationDirection === "exiting";
  return (
    <AbsoluteFill style={{ scale: sortant ? `${1 + 0.14 * p}` : `${0.88 + 0.12 * p}`,
      opacity: sortant ? 1 - 0.25 * p : 1 }}>
      {children}
    </AbsoluteFill>
  );
};

/** Morphing léger : un cercle (clip-path) se révèle et « passe » d'une scène à l'autre. */
export const Cercle: React.FC<Perso> = ({ children, presentationProgress, presentationDirection }) => {
  const p = interpolate(presentationProgress, [0, 1], [0, 1], { ...CLOTURE, easing: DOUCE });
  const sortant = presentationDirection === "exiting";
  const rayon = sortant ? 160 * (1 - p) : 160 * p;
  return (
    <AbsoluteFill style={{ clipPath: `circle(${rayon}% at 50% 46%)`,
      scale: sortant ? `${1 - 0.08 * p}` : `${1.06 - 0.06 * p}` }}>
      {children}
    </AbsoluteFill>
  );
};
