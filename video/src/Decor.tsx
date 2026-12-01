import React from "react";
import {
  AbsoluteFill,
  Img,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { aleaGraine, anime } from "./anim";
import { COLORS, FONT } from "./theme";

const GRISE = 44; // grille de fond

/** Particules lumineuses (30), positions déterministes issues d'une graine fixe. */
export const Particules: React.FC = () => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const hasard = aleaGraine(20261201);
  const particules = Array.from({ length: 30 }, (_, i) => ({
    x: hasard() * width,
    y: hasard() * height,
    taille: 2 + hasard() * 3.5,
    vitesse: 12 + hasard() * 22, // px sur la durée (dérive lente vers le haut)
    derive: 14 + hasard() * 26,
    phase: hasard() * Math.PI * 2,
    periode: 140 + hasard() * 160,
    opacite: 0.1 + hasard() * 0.14,
  }));
  return (
    <svg width={width} height={height} style={{ position: "absolute", inset: 0 }}>
      {particules.map((p, i) => {
        const x = p.x + Math.sin(frame / p.periode * Math.PI * 2 + p.phase) * p.derive;
        const y = ((p.y - (frame / 900) * p.vitesse * 30) % (height + 60) + height + 60) % (height + 60);
        const clignote = 0.75 + 0.25 * Math.sin(frame / 40 + p.phase * 3);
        return <circle key={i} cx={x} cy={y} r={p.taille} fill={COLORS.blanc} opacity={p.opacite * clignote} />;
      })}
    </svg>
  );
};

/** Fond en 3 plans : arrière flouté (halos + grille), plan moyen (taches), premier plan net (particules + vignette). */
export const Fond: React.FC = () => {
  const frame = useCurrentFrame();
  const { width } = useVideoConfig();
  return (
    <AbsoluteFill style={{ background: `radial-gradient(circle at 30% 20%, ${COLORS.fondClair} 0%, ${COLORS.fond} 70%)`, overflow: "hidden" }}>
      {/* plan arrière : halos, flou appliqué ici uniquement (temps de rendu maîtrisé) */}
      <AbsoluteFill style={{ filter: "blur(28px)", opacity: 0.9 }}>
        <div style={{ position: "absolute", width: width * 0.9, height: width * 0.9, borderRadius: "50%",
          background: `radial-gradient(circle, ${COLORS.orange}55 0%, transparent 65%)`,
          translate: `${anime(frame, 0, 900, width * 0.45, width * 0.15)}px ${anime(frame, 0, 900, width * 0.55, width * 0.35)}px` }} />
        <div style={{ position: "absolute", width: width * 0.8, height: width * 0.8, borderRadius: "50%",
          background: `radial-gradient(circle, ${COLORS.bleu}40 0%, transparent 65%)`,
          translate: `${anime(frame, 0, 900, -width * 0.3, -width * 0.05)}px ${anime(frame, 0, 900, -width * 0.25, -width * 0.05)}px` }} />
      </AbsoluteFill>
      {/* plan moyen : taches douces qui dérivent */}
      <AbsoluteFill style={{ filter: "blur(10px)", opacity: 0.5 }}>
        {[
          { x: 0.72, y: 0.24, t: 260, c: COLORS.bleu, s: 900 },
          { x: 0.16, y: 0.74, t: 240, c: COLORS.fondClair, s: 760 },
        ].map((b, i) => (
          <div key={i} style={{ position: "absolute", width: b.s, height: b.s, borderRadius: "50%",
            background: `radial-gradient(circle, ${b.c}66 0%, transparent 60%)`,
            left: width * b.x - b.s / 2, top: width * b.y - b.s / 2,
            translate: `${anime(frame, 0, 720, 0, 70 - i * 40)}px ${anime(frame, 0, 720, 0, -50 + i * 30)}px`,
            rotate: `${anime(frame, 0, 720, -6, 6 + i * 4)}deg` }} />
        ))}
      </AbsoluteFill>
      {/* grille discrète */}
      <AbsoluteFill style={{
        backgroundImage: `linear-gradient(${COLORS.blanc}08 1px, transparent 1px), linear-gradient(90deg, ${COLORS.blanc}08 1px, transparent 1px)`,
        backgroundSize: `${GRISE}px ${GRISE}px`,
        translate: `${anime(frame, 0, 900, 0, -22)}px ${anime(frame, 0, 900, 0, -14)}px`,
      }} />
      <Particules />
      {/* vignette premier plan */}
      <AbsoluteFill style={{ background: "radial-gradient(circle at 50% 45%, transparent 55%, rgba(4,12,28,0.55) 100%)" }} />
    </AbsoluteFill>
  );
};

/** Balayage de lumière : un seul passage par scène, sur le conteneur indiqué. */
export const Rebalayage: React.FC<{ debut: number; duree?: number }> = ({ debut, duree = 55 }) => {
  const frame = useCurrentFrame();
  const progression = anime(frame, debut, duree, -30, 130, "douce");
  if (frame < debut || frame > debut + duree) return null;
  return (
    <div style={{ position: "absolute", inset: 0, overflow: "hidden", pointerEvents: "none", borderRadius: "inherit" }}>
      <div style={{ position: "absolute", inset: "-30%", translate: `${progression}% 0px`,
        background: "linear-gradient(105deg, transparent 42%, rgba(255,255,255,0.16) 50%, transparent 58%)" }} />
    </div>
  );
};

export const OMBRE_CARTE = "0 18px 60px rgba(2,8,20,0.45)";

/** Déplacement de caméra lent : zoom et pan par scène, aucune image figée. */
export const Camera: React.FC<{ enfants: React.ReactNode }> = ({ enfants }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const zoom = anime(frame, 0, durationInFrames, 1.0, 1.05, "douce");
  const panX = anime(frame, 0, durationInFrames, -8, 8, "douce");
  const panY = anime(frame, 0, durationInFrames, -5, 5, "douce");
  return <AbsoluteFill style={{ scale: `${zoom}`, translate: `${panX}px ${panY}px` }}>{enfants}</AbsoluteFill>;
};

/** Marque RENEL en haut à gauche. */
export const Marque: React.FC = () => {
  const frame = useCurrentFrame();
  return (
    <div style={{ position: "absolute", top: 56, left: 80, display: "flex", alignItems: "center", gap: 14,
      fontFamily: FONT, fontWeight: 800, fontSize: 34, letterSpacing: 6, color: COLORS.blanc,
      opacity: anime(frame, 0, 15, 0, 1) }}>
      <div style={{ width: 18, height: 18, borderRadius: 4, background: COLORS.orange, rotate: "45deg" }} />
      RENEL
    </div>
  );
};

/** Badge auteur : photo ronde + nom, en bas à gauche, ombre portée douce. */
export const BadgeAuteur: React.FC<{ nom: string; role: string }> = ({ nom, role }) => {
  const frame = useCurrentFrame();
  const entree = anime(frame, 10, 25, 0, 1, "dynamique");
  return (
    <div style={{ position: "absolute", left: 56, bottom: 56, display: "flex", alignItems: "center", gap: 18,
      padding: "10px 28px 10px 10px", borderRadius: 999, background: "rgba(11,30,63,0.75)",
      border: `2px solid ${COLORS.blanc}22`, boxShadow: OMBRE_CARTE,
      opacity: entree, translate: `${interpolate(entree, [0, 1], [-40, 0])}px 0px` }}>
      <Img src={staticFile("auteur.jpg")} style={{ width: 96, height: 96, borderRadius: "50%", objectFit: "cover",
        border: `4px solid ${COLORS.orange}` }} />
      <div style={{ fontFamily: FONT, lineHeight: 1.2 }}>
        <div style={{ fontWeight: 700, fontSize: 30, color: COLORS.blanc }}>{nom}</div>
        <div style={{ fontWeight: 500, fontSize: 22, color: COLORS.gris }}>{role}</div>
      </div>
    </div>
  );
};

/** Barre de progression en bas. */
export const Progression: React.FC = () => {
  const frame = useCurrentFrame();
  const { durationInFrames, width } = useVideoConfig();
  return (
    <div style={{ position: "absolute", bottom: 0, left: 0, height: 8,
      width: anime(frame, 0, durationInFrames - 1, 0, width, "douce"),
      background: `linear-gradient(90deg, ${COLORS.bleu}, ${COLORS.orange})` }} />
  );
};
