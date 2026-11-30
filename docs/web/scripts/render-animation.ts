/**
 * Renders a CSS-animated SVG or HTML page to PNG, MP4 and GIF, frame by frame.
 *
 * One browser stays open. Every frame pauses all animations of the page (`document.getAnimations()`),
 * sets them to the frame's time and screenshots, so a frame costs tens of milliseconds and is the same on
 * every run. Never start a browser per frame: that costs 2 to 3 seconds each and made a 60 fps video take 15 minutes.
 * The frames go straight into ffmpeg, which must be on the PATH, as must a local Chrome or Edge (or CHROME_PATH).
 *
 * As a command: `bun scripts/render-animation.ts <page.svg> <out.mp4> [--fps 60] [--seconds 26] [--loops 2] [--scheme dark|light]`
 * with the size taken from the SVG's own width and height. `--seconds` defaults to the end of the first run of the longest animation.
 */
import { existsSync, mkdtempSync, readFileSync, rmSync } from 'fs';
import { tmpdir } from 'os';
import { join } from 'path';
import { parseArgs } from 'util';
import puppeteer, { type Browser, type Page } from 'puppeteer-core';

const BROWSER_CANDIDATES: string[] = [
    process.env.CHROME_PATH ?? '',
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
];

export type Scheme = 'dark' | 'light';

export interface PageOptions {
    /** The markup to show, an SVG or HTML fragment. */
    markup: string;
    width: number;
    height: number;
    /** Device pixels per CSS pixel. */
    scale?: number;
    /** The prefers-color-scheme the page sees. */
    scheme?: Scheme;
}

export interface VideoOptions extends PageOptions {
    fps: number;
    /** The length of one loop, in seconds; the end of the first run of the longest animation when left out. */
    seconds?: number;
    /** How many times the MP4 plays the loop. */
    loops?: number;
    mp4: string;
    /** A GIF of one loop at this frame rate: a GIF delay is in hundredths of a second, so it cannot follow 60 fps. */
    gif?: { path: string; fps: number };
}

const BACKGROUNDS: Record<Scheme, string> = { dark: '#0b0c0e', light: '#ffffff' };

export const hasBrowser = (): boolean => BROWSER_CANDIDATES.some((path) => path && existsSync(path));

export const launchBrowser = (): Promise<Browser> =>
    puppeteer.launch({ executablePath: BROWSER_CANDIDATES.find((path) => path && existsSync(path)), headless: true });

async function openPage(browser: Browser, options: PageOptions): Promise<Page> {
    const scheme = options.scheme ?? 'dark';
    const page = await browser.newPage();
    await page.setViewport({ width: options.width, height: options.height, deviceScaleFactor: options.scale ?? 1 });
    await page.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: scheme }]);
    await page.setContent(
        `<!doctype html><meta charset="utf-8"><style>html,body{margin:0;background:${BACKGROUNDS[scheme]}}svg{display:block}</style>${options.markup}`,
        { waitUntil: 'load' },
    );
    await page.evaluate(() => document.fonts.ready);
    return page;
}

/** Pauses every animation at `ms` and waits for the browser to paint it. */
const seek = (page: Page, ms: number): Promise<void> => page.evaluate((time) => {
    for (const animation of document.getAnimations()) {
        animation.pause();
        animation.currentTime = time;
    }
    return new Promise<void>((done) => requestAnimationFrame(() => requestAnimationFrame(() => done())));
}, ms);

/** Where the first run of the longest animation ends, in seconds. */
const firstRunEnd = (page: Page): Promise<number> => page.evaluate(() => Math.max(0, ...document.getAnimations().map((animation) => {
    const timing = animation.effect!.getComputedTiming();
    return Number(timing.delay) + Number(timing.duration);
})) / 1000);

export async function renderPng(browser: Browser, options: PageOptions & { path: string; at?: number }): Promise<void> {
    const page = await openPage(browser, options);
    await seek(page, (options.at ?? 0) * 1000);
    await page.screenshot({ path: options.path as `${string}.png`, type: 'png' });
    await page.close();
}

export async function renderVideo(browser: Browser, options: VideoOptions): Promise<void> {
    const page = await openPage(browser, options);
    const seconds = options.seconds ?? await firstRunEnd(page);
    const frames = Math.round(seconds * options.fps);
    const work = mkdtempSync(join(tmpdir(), 'render-'));
    const loop = join(work, 'loop.mp4');

    const gif = options.gif;
    const filter = gif
        ? ['-filter_complex', `[0:v]split=2[m][g];[g]fps=${gif.fps},split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=none[gif]`]
        : [];
    const mp4Map = gif ? ['-map', '[m]'] : [];
    const gifOutput = gif ? ['-map', '[gif]', '-loop', '0', gif.path] : [];
    const ffmpeg = Bun.spawn([
        'ffmpeg', '-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(options.fps), '-c:v', 'png', '-i', '-',
        ...filter, ...mp4Map, '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', '-r', String(options.fps), loop, ...gifOutput,
    ], { stdin: 'pipe', stderr: 'inherit' });

    for (let index = 0; index < frames; index++) {
        await seek(page, index * 1000 / options.fps);
        ffmpeg.stdin.write(await page.screenshot({ type: 'png' }));
    }
    await ffmpeg.stdin.end();
    await page.close();
    if (await ffmpeg.exited !== 0) throw new Error('ffmpeg failed to encode the frames');

    // Repeating the finished loop by copying keeps the frames in memory out of the encode
    const repeat = Bun.spawnSync(['ffmpeg', '-y', '-loglevel', 'error', '-stream_loop', String((options.loops ?? 1) - 1), '-i', loop, '-c', 'copy', '-movflags', '+faststart', options.mp4]);
    rmSync(work, { recursive: true });
    if (repeat.exitCode !== 0) throw new Error(`ffmpeg failed to repeat the loop: ${repeat.stderr}`);
}

if (import.meta.main) {
    const { positionals: [source, mp4], values } = parseArgs({
        allowPositionals: true,
        options: { fps: { type: 'string', default: '60' }, seconds: { type: 'string' }, loops: { type: 'string', default: '1' }, scheme: { type: 'string', default: 'dark' } },
    });
    if (!source || !mp4) throw new Error('Usage: bun scripts/render-animation.ts <page.svg> <out.mp4> [--fps 60] [--seconds 26] [--loops 2] [--scheme dark|light]');

    const markup = readFileSync(source, 'utf-8');
    const [, width, height] = /<svg[^>]*\swidth="(\d+)"[^>]*\sheight="(\d+)"/.exec(markup) ?? [];
    const browser = await launchBrowser();
    await renderVideo(browser, {
        markup, width: Number(width), height: Number(height), mp4, fps: Number(values.fps), loops: Number(values.loops),
        seconds: values.seconds ? Number(values.seconds) : undefined, scheme: values.scheme as Scheme,
    });
    await browser.close();
}
