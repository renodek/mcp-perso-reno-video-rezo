import React from "react";
import {
  AbsoluteFill,
  Audio as RemotionAudio,
  CalculateMetadataFunction,
  continueRender,
  delayRender,
  interpolate,
  staticFile,
  useVideoConfig,
} from "remotion";
import { TransitionSeries, linearTiming } from "@remotion/transitions";
import type { TransitionPresentation } from "@remotion/transitions";
import { slide } from "@remotion/transitions/slide";
import { wipe } from "@remotion/transitions/wipe";
import { z } from "zod";
import { BadgeAuteur, Fond, Marque, Progression } from "./Decor";
import { Intro, Outro, Point, SousTitres, TypeMot } from "./Scenes";
import { Cercle, ZoomContinu } from "./transitions";
import { FPS, fontsLoaded, INTRO, OUTRO, POINT, TRANSITION, totalDuration } from "./theme";

const MOT_SFX = z.object({ m: z.string(), d: z.number(), f: z.number() });

export const postRenelSchema = z.object({
  surtitre: z.string().max(30),
  titre: z.string().max(90),
  motsCles: z.string().optional(),
  points: z.array(z.string().max(130)).min(2).max(4),
  conclusion: z.string().max(70),
  cta: z.string().max(40),
  site: z.string(),
  auteurNom: z.string(),
  auteurRole: z.string(),
  format: z.enum(["carre", "vertical"]).default("carre"),
  sousTitres: z.boolean().default(false),
  sfx: z.boolean().default(true),
  // Fichier dans public/musique/ (ex. "musique/ambiance-1.mp3"). Vide = pas de musique.
  musique: z.string().default(""),
  volumeMusique: z.number().min(0).max(1).default(0.35),
  // Temps forts de la piste musicale (secondes), détectés une fois par aubio.
  beats: z.array(z.number()).default([]),
  // Voix off : un fichier par écran (dans public/voix/), durée en secondes, temps des mots optionnels.
  voix: z
    .object({
      intro: z.object({ src: z.string(), duree: z.number(), mots: z.array(MOT_SFX).optional() }),
      points: z.array(z.object({ src: z.string(), duree: z.number(), mots: z.array(MOT_SFX).optional() })),
      outro: z.object({ src: z.string(), duree: z.number(), mots: z.array(MOT_SFX).optional() }),
    })
    .nullable()
    .default(null),
});

export type PostRenelProps = z.infer<typeof postRenelSchema>;

export const defaultPostRenel: PostRenelProps = {
  surtitre: "Agents IA",
  titre: "Votre boutique peut avoir un assistant qui ne dort jamais",
  motsCles: "assistant",
  points: [
    "Il répond instantanément aux questions fréquentes de vos clients sur WhatsApp.",
    "Il enregistre les commandes et les transmet à votre équipe.",
    "Il relance les clients qui n'ont pas finalisé leur achat.",
  ],
  conclusion: "Gagnez des heures chaque semaine.",
  cta: "WhatsApp : 01 97 70 53 78",
  site: "renauddekpon.store",
  auteurNom: "Silvère Dekpon",
  auteurRole: "Fondateur · RENEL",
  format: "carre",
  sousTitres: false,
  sfx: true,
  musique: "",
  volumeMusique: 0.35,
  beats: [],
  voix: null,
};

const DEBUT_VOIX = 12; // la voix démarre 0,4 s après le début de l'écran
const MARGE_FIN = 12; // petite respiration après la phrase

/** Durée d'un écran : au moins la durée de base, sinon assez longue pour que la phrase finisse avant la transition. */
const dureeEcran = (base: number, voixSec: number | undefined, fps: number) =>
  voixSec === undefined
    ? base
    : Math.max(base, DEBUT_VOIX + Math.ceil(voixSec * fps) + MARGE_FIN + TRANSITION);

export const durees = (props: PostRenelProps, fps: number) => ({
  intro: dureeEcran(INTRO, props.voix?.intro.duree, fps),
  points: props.points.map((_, i) => dureeEcran(POINT, props.voix?.points[i]?.duree, fps)),
  outro: dureeEcran(OUTRO, props.voix?.outro.duree, fps),
});

const brutes = (props: PostRenelProps, fps: number) => {
  const d = durees(props, fps);
  return [d.intro, ...d.points, d.outro];
};

/** Minima de durée par écran pour que la voix tienne avant la transition. */
const minimaVoix = (props: PostRenelProps, fps: number) => {
  const total = props.points.length + 2;
  const seg = (i: number) =>
    i === 0 ? props.voix?.intro.duree : i === total - 1 ? props.voix?.outro.duree : props.voix?.points[i - 1]?.duree;
  return Array.from({ length: total }, (_, i) => {
    const s = seg(i);
    return s === undefined ? INTRO - 10 : DEBUT_VOIX + Math.ceil(s * fps) + MARGE_FIN + TRANSITION;
  });
};

/** Cale chaque transition (frontière entre écrans) sur le temps fort musical le plus proche (±150 ms). */
const calerSurBeats = (liste: number[], beats: number[], fps: number, minima: number[]) => {
  if (!beats.length) return liste;
  const res = [...liste];
  let cumul = 0;
  for (let i = 0; i < res.length - 1; i++) {
    cumul += res[i];
    const t = cumul / fps;
    let meilleur = 0;
    let ecart = 0.151;
    for (const b of beats) {
      const e = Math.abs(b - t);
      if (e < ecart) {
        ecart = e;
        meilleur = b;
      }
    }
    if (meilleur > 0) {
      const nv = Math.round(res[i] + (meilleur - t) * fps);
      if (nv >= minima[i] && nv > TRANSITION + 4) res[i] = nv;
    }
  }
  return res;
};

const listeDurees = (props: PostRenelProps, fps: number) =>
  calerSurBeats(brutes(props, fps), props.beats, fps, minimaVoix(props, fps));

const dureeTotale = (props: PostRenelProps, fps: number) =>
  listeDurees(props, fps).reduce((a, b) => a + b, 0) - (props.points.length + 1) * TRANSITION;

export const calculatePostRenelMetadata: CalculateMetadataFunction<PostRenelProps> = async ({ props }) => {
  await fontsLoaded;
  return { durationInFrames: props.voix ? dureeTotale(props, FPS) : totalDuration(props.points.length) };
};

const timing = linearTiming({ durationInFrames: TRANSITION });

// Rotation des transitions : jamais deux fois la même à la suite (4 distinctes : zoom, glissé, cercle, volet).
const ROTATION: TransitionPresentation<Record<string, unknown>>[] = [
  { component: ZoomContinu, props: {} },
  slide({ direction: "from-right" }),
  { component: Cercle, props: {} },
  wipe({ direction: "from-left" }),
];
const presentationPour = (i: number): TransitionPresentation<Record<string, unknown>> => ROTATION[i % ROTATION.length];

/** Temps des mots en frames absolues pour un segment. */
const motsAbsolus = (mots: { m: string; d: number; f: number }[] | undefined, debutSegment: number): TypeMot[] =>
  (mots ?? []).map((w) => ({
    mot: w.m,
    t0: debutSegment + Math.round(w.d * FPS),
    t1: debutSegment + Math.ceil(w.f * FPS),
  }));

/** Effets sonores placés aux moments clés (bibliothèque sfx/, fichiers normalisés). */
const Effets: React.FC<{
  actifs: boolean;
  debutTransition: number[];
  debutPoints: number[];
  debutOutro: number;
}> = ({ actifs, debutTransition, debutPoints, debutOutro }) => {
  if (!actifs) return null;
  return (
    <>
      {debutTransition.map((f, i) => (
        <RemotionAudio
          key={`w${i}`}
          src={staticFile(i % 2 === 0 ? "sfx/whoosh-court.wav" : "sfx/whoosh-long.wav")}
          volume={0.5}
          {...{ from: Math.max(0, f) }}
        />
      ))}
      {debutPoints.map((f, i) => (
        <RemotionAudio key={`p${i}`} src={staticFile("sfx/pop.wav")} volume={0.55} {...{ from: f + 2 }} />
      ))}
      <RemotionAudio src={staticFile("sfx/clic.wav")} volume={0.45} {...{ from: 0 }} />
      <RemotionAudio src={staticFile("sfx/impact.wav")} volume={0.6} {...{ from: debutOutro + 12 }} />
      <RemotionAudio src={staticFile("sfx/scintillement.wav")} volume={0.4} {...{ from: debutOutro + 16 }} />
    </>
  );
};

/** Musique avec ducking : -70 % pendant la voix, fondus de 200 ms. */
const Musique: React.FC<{ src: string; volume: number; intervallesVoix: [number, number][] }> = ({
  src,
  volume,
  intervallesVoix,
}) => {
  const { fps, durationInFrames } = useVideoConfig();
  const fb = Math.max(1, Math.round(0.2 * fps));
  const points: [number, number][] = [
    [0, 0],
    [fps, volume],
  ];
  for (const [i0, i1] of intervallesVoix) {
    points.push([Math.max(0, i0 - fb), volume], [i0, volume * 0.3], [i1, volume * 0.3], [i1 + fb, volume]);
  }
  points.push([durationInFrames - 1.5 * fps, volume], [durationInFrames - 1, 0]);
  points.sort((a, b) => a[0] - b[0]);
  return (
    <RemotionAudio
      src={staticFile(src)}
      loop
      volume={(f) =>
        interpolate(
          f,
          points.map((p) => p[0]),
          points.map((p) => p[1]),
          { extrapolateLeft: "clamp", extrapolateRight: "clamp" },
        )
      }
    />
  );
};

export const PostRenel: React.FC<PostRenelProps> = (props) => {
  const [handle] = React.useState(() => delayRender("Chargement des polices"));
  React.useEffect(() => {
    fontsLoaded.then(() => continueRender(handle));
  }, [handle]);

  const { fps } = useVideoConfig();
  const ds = listeDurees(props, fps);
  const vertical = props.format === "vertical";

  // débuts absolus de chaque séquence (les transitions chevauchent TRANSITION frames)
  const debuts: number[] = [];
  let cumul = 0;
  for (let i = 0; i < ds.length; i++) {
    debuts.push(cumul);
    cumul += ds[i] - (i < ds.length - 1 ? TRANSITION : 0);
  }
  // début absolu de chaque transition
  const debutTransitions: number[] = [];
  let c2 = 0;
  for (let i = 0; i < ds.length - 1; i++) {
    c2 += ds[i];
    debutTransitions.push(c2 - TRANSITION);
    c2 -= TRANSITION;
  }

  const motsDe = (i: number, debutSegment: number) => {
    const seg =
      i === 0 ? props.voix?.intro : i === ds.length - 1 ? props.voix?.outro : props.voix?.points[i - 1];
    return motsAbsolus(seg?.mots, debuts[i] + DEBUT_VOIX);
  };

  const sousTitresData: TypeMot[][] = props.voix
    ? ds.map((_, i) => motsDe(i, debuts[i])).filter((g) => g.length)
    : [];

  const intervallesVoix: [number, number][] = props.voix
    ? ds.map((_, i): [number, number] => {
        const seg =
          i === 0 ? props.voix!.intro : i === ds.length - 1 ? props.voix!.outro : props.voix!.points[i - 1];
        return [debuts[i] + DEBUT_VOIX, debuts[i] + DEBUT_VOIX + Math.ceil(seg.duree * fps)];
      })
    : [];

  return (
    <AbsoluteFill>
      <Fond />
      {props.musique ? (
        <Musique src={props.musique} volume={props.volumeMusique} intervallesVoix={intervallesVoix} />
      ) : null}
      <Effets
        actifs={props.sfx}
        debutTransition={debutTransitions}
        debutPoints={debuts.slice(1, ds.length - 1)}
        debutOutro={debuts[ds.length - 1]}
      />
      <TransitionSeries>
        {ds.map((duree, i) => {
          const dernier = i === ds.length - 1;
          const seg =
            i === 0 ? props.voix?.intro : dernier ? props.voix?.outro : props.voix?.points[i - 1];
          return [
            i > 0 ? (
              <TransitionSeries.Transition
                key={`t${i}`}
                presentation={presentationPour(i - 1)}
                timing={timing}
              />
            ) : null,
            <TransitionSeries.Sequence
              key={`s${i}`}
              name={dernier ? "Outro" : i === 0 ? "Intro" : `Point ${i}`}
              durationInFrames={duree}
            >
              {i === 0 ? (
                <Intro
                  surtitre={props.surtitre}
                  titre={props.titre}
                  motsCles={props.motsCles}
                  vertical={vertical}
                  tempsTitre={motsDe(0, debuts[0])}
                />
              ) : dernier ? (
                <Outro conclusion={props.conclusion} cta={props.cta} site={props.site} vertical={vertical} />
              ) : (
                <Point numero={i} texte={props.points[i - 1]} vertical={vertical} />
              )}
              {seg?.src ? (
                <RemotionAudio src={staticFile(seg.src)} volume={1} {...{ from: DEBUT_VOIX }} />
              ) : null}
            </TransitionSeries.Sequence>,
          ];
        })}
      </TransitionSeries>
      {props.sousTitres && sousTitresData.length ? (
        <SousTitres groupes={sousTitresData} vertical={vertical} />
      ) : null}
      <Marque />
      <BadgeAuteur nom={props.auteurNom} role={props.auteurRole} />
      <Progression />
    </AbsoluteFill>
  );
};
