import React from "react";
import { Composition } from "remotion";
import {
  calculatePostRenelMetadata,
  defaultPostRenel,
  PostRenel,
  postRenelSchema,
} from "./PostRenel";
import { FPS, totalDuration } from "./theme";

export const RemotionRoot: React.FC = () => {
  return (
    <>
      {/* Carré 1080x1080 : Facebook + Threads */}
      <Composition
        id="PostRenel"
        component={PostRenel}
        width={1080}
        height={1080}
        fps={FPS}
        durationInFrames={totalDuration(defaultPostRenel.points.length)}
        schema={postRenelSchema}
        defaultProps={defaultPostRenel}
        calculateMetadata={calculatePostRenelMetadata}
      />
      {/* Vertical 1080x1920 : Reels / Stories */}
      <Composition
        id="PostRenelVertical"
        component={PostRenel}
        width={1080}
        height={1920}
        fps={FPS}
        durationInFrames={totalDuration(defaultPostRenel.points.length)}
        schema={postRenelSchema}
        defaultProps={defaultPostRenel}
        calculateMetadata={calculatePostRenelMetadata}
      />
    </>
  );
};
