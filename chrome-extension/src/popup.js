const elements = {
  openLocal: document.querySelector("#openLocal"),
  status: document.querySelector("#status"),
  trackSummary: document.querySelector("#trackSummary"),
  videoTitle: document.querySelector("#videoTitle")
};

elements.openLocal.addEventListener("click", openLocalApp);

loadCurrentTabTitle().catch((error) => {
  setStatus(error.message);
});

async function openLocalApp() {
  setBusy(true);
  try {
    const tab = await getActiveTab();
    if (!isYouTubeUrl(tab.url)) {
      throw new Error("현재 탭이 YouTube 영상 페이지가 아닙니다.");
    }

    const protocolUrl = `yst://open?url=${encodeURIComponent(tab.url)}`;
    await chrome.tabs.update(tab.id, { url: protocolUrl });
    setStatus("자막 생성기로 URL을 보냈습니다. 확인창이 뜨면 허용해주세요.");
  } catch (error) {
    setStatus(`오류: ${error.message}`);
  } finally {
    setBusy(false);
  }
}

async function loadCurrentTabTitle() {
  const tab = await getActiveTab();
  elements.videoTitle.textContent = tab.title || "YouTube Subtitle Translator";
  if (!isYouTubeUrl(tab.url)) {
    setStatus("YouTube 영상 페이지에서 버튼을 눌러주세요.");
    elements.trackSummary.textContent = "현재 탭은 YouTube 영상 페이지가 아닙니다.";
  }
}

async function getActiveTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.url) {
    throw new Error("현재 탭 URL을 읽지 못했습니다.");
  }
  return tab;
}

function isYouTubeUrl(url) {
  try {
    const parsed = new URL(url);
    return parsed.hostname.includes("youtube.com") || parsed.hostname.includes("youtu.be");
  } catch {
    return false;
  }
}

function setBusy(isBusy) {
  elements.openLocal.disabled = isBusy;
}

function setStatus(message) {
  elements.status.textContent = message;
}
