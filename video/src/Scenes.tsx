import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { anime, rebond, ressort } from "./anim";
import { Rebalayage, OMBRE_CARTE } from "./Decor";
import { COLORS, FONT } from "./theme";

export type Mot = { m: string; d: number; f: number }; // mot, début/fin en secondes (relatifs au segment)

export type TypeMot = { mot: string; t0: number; t1: number }; // temps absolus en images

const zone = (vertical: boolean): React.CSSProperties => ({
  justifyContent: "center",
  padding: vertical ? "300px 80px 330px 80px" : "170px 90px 210px 90px",
  fontFamily: FONT,
  color: COLORS.blanc,
});

/** La valeur orange d'un mot si c'est un mot-clé (ou surligné par temps). */
const estCle = (mot: string, cles: string[]) =>
  cles.includes(mot.toLowerCase().replace(/[^\p{L}\p{N}]/gu, ""));

/** Titre découpé en mots : entrées en cascade ; les mots-clés s'allument quand ils sont prononcés. */
const MotsAnimes: React.FC<{
  texte: string; debut: number; taille: number; surligne?: string;
  temps?: TypeMot[]; // temps absolus (images) des mots prononcés
}> = ({ texte, debut, taille, surligne, temps }) => {
  const frame = useCurrentFrame();
  const mots = texte.split(" ");
  const cles = (surligne ?? "").toLowerCase().split(" ").filter(Boolean);
  const prononces = new Map<string, number>();
  if (temps) {
    for (const t of temps) {
      const c = t.mot.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
      if (cles.includes(c)) prononces.set(c, Math.round(t.t0));
    }
  }
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: `0 ${taille * 0.26}px`, fontWeight: 800,
      fontSize: taille, lineHeight: 1.12 }}>
      {mots.map((mot, i) => {
        const c = mot.toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
        const t = temps?.length ? (prononces.get(c) ?? debut + i * 3) : debut + i * 3;
        const allume = estCle(mot, cles) && (!temps?.length || frame >= t);
        const montant = temps?.length && estCle(mot, cles)
          ? anime(frame, t, 12, 14, 0, "dynamique")
          : anime(frame, t, 14, 40, 0, "dynamique");
        return (
          <span key={i} style={{ display: "inline-block", color: allume ? COLORS.orange : COLORS.blanc,
            opacity: anime(frame, t, 12, 0, 1), translate: `0px ${montant}px` }}>
            {mot}
          </span>
        );
      })}
    </div>
  );
};

export const Intro: React.FC<{
  surtitre: string; titre: string; motsCles?: string; vertical: boolean; tempsTitre?: TypeMot[];
}> = ({ surtitre, titre, motsCles, vertical, tempsTitre }) => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={zone(vertical)}>
      <div style={{ alignSelf: "flex-start", padding: "12px 26px", borderRadius: 999, background: COLORS.orange,
        fontWeight: 800, fontSize: 30, letterSpacing: 3, textTransform: "uppercase", marginBottom: 36,
        opacity: anime(frame, 0, 10, 0, 1),
        scale: `${ressort(frame, 0, 12)}` }}>
        {surtitre}
      </div>
      <div style={{ position: "relative" }}>
        <MotsAnimes texte={titre} debut={8} taille={(vertical ? 66 : 72) + (titre.length > 60 ? -14 : 14)}
          surligne={motsCles} temps={tempsTitre} />
        <Rebalayage debut={26} />
      </div>
    </AbsoluteFill>
  );
};

export const Point: React.FC<{ numero: number; texte: string; vertical: boolean }> = ({ numero, texte, vertical }) => {
  const frame = useCurrentFrame();
  const chute = rebond(frame, 0);
  return (
    <AbsoluteFill style={zone(vertical)}>
      <div style={{ fontWeight: 800, fontSize: 170, lineHeight: 1, color: COLORS.orange,
        textShadow: `0 0 40px ${COLORS.orange}66`, marginBottom: 20,
        opacity: anime(frame, 0, 10, 0, 1),
        translate: `${anime(frame, 0, 18, -80, 0, "dynamique")}px 0px`,
        scale: `${0.7 + 0.3 * chute}` }}>
        {String(numero).padStart(2, "0")}
      </div>
      <div style={{ height: 8, width: anime(frame, 6, 24, 0, 160), background: COLORS.bleu,
        borderRadius: 4, marginBottom: 36 }} />
      {/* carte du texte : panneau arrondi, ombre douce, balayage une fois */}
      <div style={{ position: "relative", alignSelf: "stretch", padding: "34px 38px", borderRadius: 28,
        background: `${COLORS.fondClair}B3`, boxShadow: OMBRE_CARTE, border: `1px solid ${COLORS.blanc}14`,
        opacity: anime(frame, 10, 20, 0, 1),
        translate: `0px ${anime(frame, 10, 26, 30, 0, "dynamique")}px` }}>
        <div style={{ fontWeight: 700, fontSize: (vertical ? 48 : 54) + (texte.length > 90 ? -8 : 2),
          lineHeight: 1.25 }}>{texte}</div>
        <Rebalayage debut={22} />
      </div>
    </AbsoluteFill>
  );
};

export const Outro: React.FC<{ conclusion: string; cta: string; site: string; vertical: boolean }> = ({
  conclusion, cta, site, vertical,
}) => {
  const frame = useCurrentFrame();
  const pulse = 1 + 0.03 * Math.sin(frame / 6);
  const apparitionCta = rebond(frame, 14, 30);
  return (
    <AbsoluteFill style={{ ...zone(vertical), alignItems: "center", textAlign: "center" }}>
      <div style={{ position: "relative", fontWeight: 800, fontSize: vertical ? 62 : 70, lineHeight: 1.15,
        marginBottom: 56, opacity: anime(frame, 0, 14, 0, 1),
        scale: `${anime(frame, 0, 18, 0.9, 1, "dynamique")}` }}>
        {conclusion}
        <Rebalayage debut={20} />
      </div>
      <div style={{ padding: "26px 48px", borderRadius: 999, background: COLORS.orange, fontWeight: 800,
        fontSize: 44, boxShadow: `0 0 60px ${COLORS.orange}88, ${OMBRE_CARTE}`,
        opacity: anime(frame, 14, 14, 0, 1),
        scale: `${frame > 34 ? pulse : 0.7 + 0.3 * apparitionCta}` }}>
        {cta}
      </div>
      <div style={{ marginTop: 34, fontWeight: 500, fontSize: 36, color: COLORS.gris,
        opacity: anime(frame, 26, 18, 0, 1) }}>
        {site}
      </div>
    </AbsoluteFill>
  );
};

/** Sous-titres animés mot à mot (« karaoké ») : le mot courant s'allume en orange. */
export const SousTitres: React.FC<{ groupes: TypeMot[][]; vertical: boolean }> = ({ groupes, vertical }) => {
  const frame = useCurrentFrame();
  const { width } = useVideoConfig();
  const actif = groupes.findIndex((g) => g.length && frame >= g[0].t0 && frame <= g[g.length - 1].t1 + 20);
  if (actif < 0) return null;
  return (
    <div style={{ position: "absolute", left: width * 0.08, right: width * 0.08,
      bottom: vertical ? 330 : 210, display: "flex", flexWrap: "wrap", justifyContent: "center",
      gap: `6px 14px`, fontFamily: FONT, fontWeight: 700,
      fontSize: vertical ? 44 : 38, lineHeight: 1.25, textShadow: "0 2px 14px rgba(2,8,20,0.9)" }}>
      {groupes[actif].map((t, i) => {
        const dit = frame >= t.t1;
        const courant = frame >= t.t0 && frame < t.t1;
        const entree = anime(frame, t.t0 - 2, 8, 0, 1);
        return (
          <span key={i} style={{ display: "inline-block",
            color: courant ? COLORS.orange : dit ? COLORS.blanc : `${COLORS.blanc}`,
            opacity: dit ? 0.85 : entree * (courant ? 1 : 0.4),
            scale: courant ? "1.06" : "1", translate: courant ? "0px -3px" : "0px 0px" }}>
            {t.mot}
          </span>
        );
      })}
    </div>
  );
};
