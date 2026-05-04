export const OUTPUT_MODES = {
  raw_cue: "기본형식",
  sentence_grouped: "합치기",
  plain_text: "전체"
};

export const OUTPUT_MODE_LABELS = {
  raw_cue: "기본 자막 형식",
  sentence_grouped: "문장끼리 합치기",
  plain_text: "본문 전체"
};

export const TRANSLATION_MODES = {
  source_only: "원문",
  korean_only: "한국어",
  bilingual_source_ko: "병기"
};

export const TRANSLATION_MODE_LABELS = {
  source_only: "원문",
  korean_only: "한국어",
  bilingual_source_ko: "원문-한국어 병기"
};

export const DEFAULT_SETTINGS = {
  outputMode: "raw_cue",
  translationMode: "source_only",
  exportFormat: "txt",
  startTime: "",
  endTime: "",
  groupGapSec: 1.2,
  groupMaxDurationSec: 12,
  groupMaxChars: 220
};
