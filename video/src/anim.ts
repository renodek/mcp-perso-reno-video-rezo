// Presets d'animation centralisés : aucune courbe linéaire pour les entrées/sorties/déplacements.
import { Easing, interpolate, spring, useVideoConfig } from "remotion";

export const CLOTURE = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

export const COURBES = {
  /** ease-in-out classique (symétrique) */
  douce: Easing.bezier(0.65, 0, 0.35, 1),
  /** démarre vite, amortit en douceur (entrées) */
  dynamique: Easing.bezier(0.16, 1, 0.3, 1),
  /** accélération en fin (sorties) */
  sortie: Easing.bezier(0.4, 0, 1, 1),
} as const;

export type Courbe = keyof typeof COURBES;

/** Interpolation bornée avec un preset de courbe. */
export const anime = (
  frame: number,
  debut: number,
  duree: number,
  de: number,
  vers: number,
  courbe: Courbe = "douce",
) => interpolate(frame, [debut, debut + duree], [de, vers], { ...CLOTURE, easing: COURBES[courbe] });

/** Rebond réglé (overshoot léger) pour les éléments d'appel : chiffres, CTA. */
export const rebond = (frame: number, debut: number, duree = 26) => {
  const { fps } = useVideoConfig();
  return spring({ frame: frame - debut, fps, durationInFrames: duree, config: { damping: 9, mass: 0.8, stiffness: 130 } });
};

/** Ressort amorti sans overshoot visible (badges, cartes). */
export const ressort = (frame: number, debut: number, amortissement = 14, duree = 30) => {
  const { fps } = useVideoConfig();
  return spring({ frame: frame - debut, fps, durationInFrames: duree, config: { damping: amortissement, mass: 0.9, stiffness: 110 } });
};

/** PRNG déterministe (mulberry32) : positions de particules et phases, reproductibles rendu après rendu. */
export const aleaGraine = (graine: number) => {
  let a = graine >>> 0;
  return () => {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
};
