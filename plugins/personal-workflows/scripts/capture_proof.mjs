// Captioned recordings and boxed pictures for a PR. Pass in a browser launched with Playwright.
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const FRAME_PATH = '/__recording';
const SETTLE_MS = 700;
const RESULT_MS = 1500;
const TYPING_MS = 60;

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, Math.max(0, ms)));
const readingTime = (text) => Math.max(2000, 1000 + text.length * 45);
const barHeight = (width) => (width < 900 ? 112 : 72);

const recordingPage = (height, bar) => `<!doctype html><meta charset="utf-8"><style>
  * { box-sizing: border-box; margin: 0 }
  body { background: #0f1f3d; overflow: hidden; font: 500 20px/1.35 system-ui, sans-serif }
  iframe { display: block; border: 0; width: 100vw; height: ${height}px; background: #fff }
  #bar { height: ${bar}px; padding: 0 28px; display: flex; align-items: center; gap: 20px; color: #fff; overflow: hidden }
  #label { flex: none; color: #7fe3d4; font-size: 15px; font-weight: 700; letter-spacing: .12em; text-transform: uppercase }
  #text { border-left: 2px solid #4a5f86; padding-left: 20px }
  #ring { position: fixed; width: 40px; height: 40px; margin: -20px; border: 4px solid #e11d48; border-radius: 50%;
    background: #e11d4833; opacity: 0; pointer-events: none }
</style><iframe name="app"></iframe><div id="bar"><span id="label"></span><span id="text"></span></div><div id="ring"></div>`;

export async function startRecording(browser, { file, width = 1440, height = 900, contextOptions = {} }) {
  const bar = barHeight(width);
  const size = { width, height: height + bar };
  const videoFolder = await mkdtemp(join(tmpdir(), 'recording-'));
  const context = await browser.newContext({
    serviceWorkers: 'block',
    ...contextOptions,
    viewport: size,
    recordVideo: { dir: videoFolder, size },
  });
  await context.route(
    (url) => url.pathname === FRAME_PATH,
    (route) => route.fulfill({ contentType: 'text/html', body: recordingPage(height, bar) }),
  );
  const page = await context.newPage();
  let captionEnds = 0;
  let resultEnds = 0;
  let isFramingAllowed = false;

  const showCaption = async (label, text) => {
    const isCutOff = await page.evaluate(
      ([label, text]) => {
        document.querySelector('#label').textContent = label;
        document.querySelector('#text').textContent = text;
        const bar = document.querySelector('#bar');
        return bar.scrollHeight > bar.clientHeight || bar.scrollWidth > bar.clientWidth;
      },
      [label, text],
    );
    if (isCutOff) throw new Error(`This caption doesn't fit, make it shorter: ${text}`);
    captionEnds = Date.now() + readingTime(text);
  };

  const holdCaption = () => wait(Math.max(captionEnds, resultEnds) - Date.now());

  const loadApp = (url) =>
    page.evaluate(
      (url) =>
        new Promise((resolve) => {
          const frame = document.querySelector('iframe');
          frame.addEventListener('load', resolve, { once: true });
          frame.src = url;
        }),
      url,
    );

  const allowFraming = async () => {
    isFramingAllowed = true;
    await context.route('**/*', async (route) => {
      const request = route.request();
      if (request.resourceType() !== 'document' || request.method() !== 'GET') return route.fallback();
      if (new URL(request.url()).pathname === FRAME_PATH) return route.fallback();
      const response = await route.fetch({ maxRedirects: 0 });
      if (response.status() >= 300 && response.status() < 400) return route.fallback();
      const { 'x-frame-options': _, 'content-security-policy': __, ...headers } = response.headers();
      return route.fulfill({ response, headers });
    });
  };

  const ring = async (locator) => {
    await locator.scrollIntoViewIfNeeded();
    const box = await locator.boundingBox();
    if (!box) throw new Error(`Nothing on screen to click: ${locator}`);
    await page.evaluate(
      ([x, y]) => {
        const ring = document.querySelector('#ring');
        ring.style.left = `${x}px`;
        ring.style.top = `${y}px`;
        ring.animate([{ opacity: 0, scale: 1.8 }, { opacity: 1, scale: 1, offset: 0.4 }, { opacity: 1, offset: 0.8 }, { opacity: 0 }], 900);
      },
      [box.x + box.width / 2, box.y + box.height / 2],
    );
    await wait(500);
  };

  return {
    // A new frame after every open(), so read it again each time.
    get app() {
      return page.frame({ name: 'app' });
    },

    async open(url, label, text) {
      await holdCaption();
      await page.goto(new URL(FRAME_PATH, url).href);
      await showCaption(label, text);
      await loadApp(url);
      if (this.app.url().startsWith('chrome-error:') && !isFramingAllowed) {
        await allowFraming();
        await loadApp(url);
      }
      if (this.app.url().startsWith('chrome-error:')) throw new Error(`Couldn't open ${url} in the recording`);
      captionEnds = Date.now() + readingTime(text);
      await wait(SETTLE_MS);
    },

    async caption(label, text) {
      await holdCaption();
      await showCaption(label, text);
      await wait(SETTLE_MS);
    },

    async click(locator) {
      await ring(locator);
      await locator.click();
      resultEnds = Date.now() + RESULT_MS;
    },

    async type(locator, text) {
      await ring(locator);
      await locator.click();
      await locator.pressSequentially(text, { delay: TYPING_MS });
      resultEnds = Date.now() + RESULT_MS;
    },

    async finish() {
      await holdCaption();
      const video = page.video();
      await context.close();
      await video.saveAs(file);
      await rm(videoFolder, { recursive: true });
    },
  };
}

// Takes the full page. boxes: [{ locator } or { x, y, width, height }], measured from the top left of the page.
export async function savePicture(page, { file, boxes = [] }) {
  const scroll = await page.evaluate(() => ({ x: scrollX, y: scrollY }));
  const places = [];
  for (const { locator, ...rect } of boxes) {
    const place = locator ? await locator.boundingBox() : rect;
    if (!place) throw new Error(`Nothing on screen to box: ${locator}`);
    places.push(locator ? { ...place, x: place.x + scroll.x, y: place.y + scroll.y } : place);
  }

  const picture = await page.screenshot({ fullPage: true, animations: 'disabled' });
  const scale = await page.evaluate(() => devicePixelRatio);
  const context = await page.context().browser().newContext({ deviceScaleFactor: scale });
  const sheet = await context.newPage();
  await sheet.setContent(`<!doctype html><style>
    body { margin: 0 }
    #sheet { position: relative; width: max-content; overflow: hidden }
    img { display: block }
    .box { position: absolute; box-sizing: border-box; border: 3px solid #dc2626; border-radius: 6px }
  </style><div id="sheet"><img src="data:image/png;base64,${picture.toString('base64')}"></div>`);
  await sheet.evaluate(
    async ({ places, scale }) => {
      const image = document.querySelector('img');
      await image.decode();
      const width = image.naturalWidth / scale;
      const height = image.naturalHeight / scale;
      image.style.width = `${width}px`;
      for (const place of places) {
        const left = Math.max(0, place.x - 6);
        const top = Math.max(0, place.y - 6);
        const right = Math.min(width, place.x + place.width + 6);
        const bottom = Math.min(height, place.y + place.height + 6);
        if (right <= left || bottom <= top) throw new Error('A box is outside the page');
        const box = document.querySelector('#sheet').appendChild(document.createElement('div'));
        box.className = 'box';
        Object.assign(box.style, { left: `${left}px`, top: `${top}px`, width: `${right - left}px`, height: `${bottom - top}px` });
      }
    },
    { places, scale },
  );
  await sheet.locator('#sheet').screenshot({ path: file });
  await context.close();
}

// Evenly spaced stills, to look through a recording before it goes on a PR.
export async function saveStills(browser, { file, folder, count = 8 }) {
  const page = await browser.newPage();
  await page.setContent('<style>body { margin: 0 }</style><video muted></video>');
  const seconds = await page.evaluate(async (data) => {
    const video = document.querySelector('video');
    const isLoaded = new Promise((resolve, reject) => {
      video.onloadeddata = resolve;
      video.onerror = () => reject(new Error("The recording won't play"));
    });
    video.src = `data:video/webm;base64,${data}`;
    await isLoaded;
    return video.duration;
  }, (await readFile(file)).toString('base64'));
  for (let index = 0; index < count; index++) {
    await page.evaluate(
      (time) =>
        new Promise((resolve) => {
          const video = document.querySelector('video');
          video.onseeked = resolve;
          video.currentTime = time;
        }),
      (seconds * (index + 0.5)) / count,
    );
    await page.locator('video').screenshot({ path: join(folder, `still-${String(index + 1).padStart(2, '0')}.png`) });
  }
  await page.close();
  return seconds;
}
