import assert from "node:assert/strict";
import { buildFilename, renderExport } from "../src/exporter.js";

const segments = [
  {
    segmentId: 1,
    startSec: 2.72,
    endSec: 6.64,
    sourceTextDisplay: "Mr. Leer, I'm sorry. What is your",
    koText: "리어 씨, 죄송해요.",
    sourceCueIds: [1],
    mode: "raw_cue"
  }
];

assert.equal(
  buildFilename("유튜브 제목: 테스트?", "raw_cue", "bilingual_source_ko", "txt"),
  "유튜브 제목 테스트_기본형식_병기.txt"
);

const txt = renderExport(segments, {
  outputMode: "raw_cue",
  translationMode: "bilingual_source_ko",
  exportFormat: "txt"
});
assert.match(txt, /\[00:00:02\.720 --> 00:00:06\.640\]/);
assert.match(txt, /Mr\. Leer/);
assert.match(txt, /리어 씨/);

const srt = renderExport(segments, {
  outputMode: "raw_cue",
  translationMode: "source_only",
  exportFormat: "srt"
});
assert.match(srt, /1\n00:00:02,720 --> 00:00:06,640/);

const overlappingSrt = renderExport([
  {
    segmentId: 1,
    startSec: 1.0,
    endSec: 3.0,
    sourceTextDisplay: "First.",
    koText: "",
    sourceCueIds: [1],
    mode: "raw_cue"
  },
  {
    segmentId: 2,
    startSec: 2.5,
    endSec: 4.0,
    sourceTextDisplay: "Second.",
    koText: "",
    sourceCueIds: [2],
    mode: "raw_cue"
  }
], {
  outputMode: "raw_cue",
  translationMode: "source_only",
  exportFormat: "srt"
});
assert.match(overlappingSrt, /00:00:01,000 --> 00:00:02,499/);
assert.match(overlappingSrt, /00:00:02,500 --> 00:00:04,000/);

console.log("extension exporter tests passed");
