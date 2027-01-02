// Captioned recordings and boxed pictures for a PR. Pass in Chromium launched with Playwright.
import { rmSync } from 'node:fs';
import { mkdtemp, readFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const FRAME_PATH = '/__recording';
const SETTLE_MS = 700;
const RESULT_MS = 1500;
const TYPING_MS = 60;

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, Math.max(0, ms)));
const readingTime = (text) => Math.max(2000, 1000 + text.length * 45);
const barHeight = (width) => (width < 900 ? 112 : 72);

const recordingPage = (height, bar, cursor) => `<!doctype html><meta charset="utf-8"><style>
  * { box-sizing: border-box; margin: 0 }
  body { background: #0f1f3d; overflow: hidden; font: 500 20px/1.35 system-ui, sans-serif }
  iframe { display: block; border: 0; width: 100vw; height: ${height}px; background: #fff }
  #bar { height: ${bar}px; padding: 0 28px; display: flex; align-items: center; gap: 20px; color: #fff; overflow: hidden }
  #label { flex: none; color: #7fe3d4; font-size: 15px; font-weight: 700; letter-spacing: .12em; text-transform: uppercase }
  #text { border-left: 2px solid #4a5f86; padding-left: 20px }
  #ring { position: fixed; left: 0; top: 0; width: 44px; height: 44px; margin: -22px; border: 4px solid #e11d48;
    border-radius: 50%; background: #e11d4833; opacity: 0; pointer-events: none }
  #cursor { position: fixed; left: -3px; top: -2px; width: 26px; translate: ${cursor.x}px ${cursor.y}px; pointer-events: none;
    filter: drop-shadow(0 1px 2px #0006) }
</style><iframe name="app"></iframe><div id="bar"><span id="label"></span><span id="text"></span></div><div id="ring"></div>
<svg id="cursor" viewBox="0 0 24 24"><path d="M3 2v17.5l4.6-4.3 3 6.8 3-1.3-3-6.7H17z" fill="#111" stroke="#fff" stroke-width="1.5" stroke-linejoin="round"/></svg>`;

// Serves pages again without the headers that keep them out of a frame. Playwright's own routes skip redirects.
const allowFraming = async (context, page) => {
  const session = await context.newCDPSession(page);
  const isBlocking = ({ name, value }) =>
    /^x-frame-options$/i.test(name) || (/^content-security-policy$/i.test(name) && /frame-ancestors/i.test(value));
  const isOutdated = ({ name }) => /^(content-encoding|content-length|transfer-encoding)$/i.test(name);

  session.on('Fetch.requestPaused', async ({ requestId, responseStatusCode: status, responseHeaders: headers = [] }) => {
    try {
      const isRedirect = status >= 300 && status < 400;
      if (!status || isRedirect || !headers.some(isBlocking)) return await session.send('Fetch.continueRequest', { requestId });
      const { body, base64Encoded } = await session.send('Fetch.getResponseBody', { requestId });
      await session.send('Fetch.fulfillRequest', {
        requestId,
        responseCode: status,
        responseHeaders: headers.filter((header) => !isBlocking(header) && !isOutdated(header)),
        body: base64Encoded ? body : Buffer.from(body).toString('base64'),
      });
    } catch {
      // The page moved on or closed while this was loading.
    }
  });
  await session.send('Fetch.enable', { patterns: [{ resourceType: 'Document', requestStage: 'Response' }] });
};

export async function startRecording(browser, { file, width = 1440, height = 900, contextOptions = {} }) {
  const bar = barHeight(width);
  const size = { width, height: height + bar };
  const videoFolder = await mkdtemp(join(tmpdir(), 'recording-'));
  process.on('exit', () => rmSync(videoFolder, { recursive: true, force: true, maxRetries: 3 }));
  const context = await browser.newContext({
    serviceWorkers: 'block',
    ...contextOptions,
    viewport: size,
    recordVideo: { dir: videoFolder, size },
  });
  await context.route(
    (url) => url.pathname === FRAME_PATH,
    (route) => route.fulfill({ contentType: 'text/html', body: recordingPage(height, bar, cursor) }),
  );
  const page = await context.newPage();
  await allowFraming(context, page);
  let cursor = { x: width / 2, y: height / 2 };
  let captionEnds = 0;
  let resultEnds = 0;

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

  const checkAppLoaded = () => {
    const isErrorPage = page.frame({ name: 'app' }).url().startsWith('chrome-error:');
    if (isErrorPage) throw new Error("The app didn't load in the recording");
  };

  const moveCursor = async (locator) => {
    await locator.scrollIntoViewIfNeeded();
    const box = await locator.boundingBox();
    if (!box) throw new Error(`Nothing on screen to point at: ${locator}`);
    const from = cursor;
    const to = { x: box.x + box.width / 2, y: box.y + box.height / 2 };
    const duration = Math.min(1100, 450 + Math.hypot(to.x - from.x, to.y - from.y) * 0.6);
    await page.evaluate(
      ([to, duration]) => {
        const style = document.querySelector('#cursor').style;
        style.transition = `translate ${duration}ms ease-in-out`;
        style.translate = `${to.x}px ${to.y}px`;
      },
      [to, duration],
    );
    const started = Date.now();
    for (let done = 0; done < 1; ) {
      done = Math.min(1, (Date.now() - started) / duration);
      const eased = (1 - Math.cos(Math.PI * done)) / 2;
      await page.mouse.move(from.x + (to.x - from.x) * eased, from.y + (to.y - from.y) * eased);
      await wait(30);
    }
    cursor = to;
    await wait(150);
  };

  const showClick = () =>
    page.evaluate(({ x, y }) => {
      const ring = document.querySelector('#ring');
      ring.style.translate = `${x}px ${y}px`;
      ring.animate([{ opacity: 1, scale: 0.3 }, { opacity: 0, scale: 1.3 }], { duration: 600, easing: 'ease-out' });
    }, cursor);

  const click = async (locator) => {
    await moveCursor(locator);
    await showClick();
    await locator.click();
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
      checkAppLoaded();
      captionEnds = Date.now() + readingTime(text);
      await wait(SETTLE_MS);
    },

    async caption(label, text) {
      await holdCaption();
      checkAppLoaded();
      await showCaption(label, text);
      await wait(SETTLE_MS);
    },

    async hover(locator) {
      await moveCursor(locator);
      resultEnds = Date.now() + RESULT_MS;
    },

    async click(locator) {
      await click(locator);
      resultEnds = Date.now() + RESULT_MS;
    },

    async type(locator, text) {
      await click(locator);
      await locator.pressSequentially(text, { delay: TYPING_MS });
      resultEnds = Date.now() + RESULT_MS;
    },

    async finish() {
      await holdCaption();
      checkAppLoaded();
      const video = page.video();
      await context.close();
      await video.saveAs(file);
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
