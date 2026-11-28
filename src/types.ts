export type CaptureMode = "page" | "scroll";
export type ScrollSubmode = "manual" | "auto";

export interface CaptureConfig {
  captureMode: CaptureMode;
  scrollSubmode: ScrollSubmode;
  outputDir: string;
  sessionName: string;
  imageFormat: "PNG" | "JPEG";
  jpegQuality: number;
  filenamePrefix: string;

  pollIntervalMs: number;
  whitePixelThreshold: number;
  whiteRatioThreshold: number;
  minStdDev: number;
  changePixelDiff: number;
  changeRatioThreshold: number;
  stabilityMs: number;
  stabilityMaxDiff: number;
  captureFirstFrame: boolean;
  enableDedup: boolean;
  dedupHammingThreshold: number;
  enableAssistTurn: boolean;
  assistTurnIntervalMs: number;
  assistTurnStopRetries: number;

  scrollPollIntervalMs: number;
  scrollAutoStepNotches: number;
  scrollAutoDelayMs: number;
  scrollBottomStopRetries: number;
  scrollStripHeight: number;
  scrollMinShiftPx: number;
  scrollMatchThreshold: number;
  scrollAutoStickyDetect: boolean;

  selectShortcutEnabled: boolean;
  selectShortcut: string;
}

export interface HistoryRecord {
  id: string;
  title: string;
  createdAt: string;
  isScroll: boolean;
  sessionDir: string;
  prefix: string;
  stitchedPath: string | null;
  stitchCount: number;
  regionAspectRatio: number;
  hidden: boolean;
  itemCount: number;
}

export interface HistoryBuckets {
  visible: HistoryRecord[];
  hidden: HistoryRecord[];
}

export interface MonitorSnapshot {
  monitorId: number;
  name: string;
  x: number;
  y: number;
  width: number;
  height: number;
  scaleFactor: number;
  logicalX: number;
  logicalY: number;
  logicalW: number;
  logicalH: number;
  dataUrl: string;
}

export interface CaptureRegion {
  monitorId: number;
  relX: number;
  relY: number;
  width: number;
  height: number;
  logicalX: number;
  logicalY: number;
  logicalW: number;
  logicalH: number;
  physCenterX: number;
  physCenterY: number;
}

export interface ReviewPayload {
  isScroll: boolean;
  sessionDir: string;
  prefix: string;
  imagePaths: string[];
  stitchedPath: string | null;
  stitchCount: number;
  regionAspectRatio: number;
}

export interface SlideCapturedEvent {
  path: string;
  count: number;
  thumbDataUrl: string;
}

export interface ScrollStitchedEvent {
  totalHeight: number;
  stitchCount: number;
  thumbDataUrl: string;
}

export interface MonitorStatusEvent {
  text: string;
  color: string;
}

export interface PermissionStatus {
  isMacos: boolean;
  screenRecording: boolean;
  accessibility: boolean;
}
