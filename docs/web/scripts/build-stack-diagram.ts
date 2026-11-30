/**
 * Writes the shareable "who makes what" diagram to public/img/stack/, for every language and theme:
 * an animated SVG for the web and GitHub, a PNG for forums, and for the dark theme a looping GIF and
 * MP4 of the finished diagram with its spark running, since Discord previews neither SVG nor its motion.
 *
 * Images are frames from a local Chrome or Edge, rendered by render-animation.ts, which also needs ffmpeg
 * on the PATH; they are skipped when either is missing. Outputs are committed, so run this
 * after editing src/components/stackDiagram.ts.
 */
import { mkdirSync, readFileSync, writeFileSync } from 'fs';
import { join } from 'path';
import { STACK_PALETTES, STACK_SIZE, STACK_TEXT, stackDiagramSvg } from '../src/components/stackDiagram';
import { hasBrowser, launchBrowser, renderPng, renderVideo } from './render-animation';
import type { Language } from '../src/context/LanguageContext';

const OUTPUT_DIR: string = join(import.meta.dir, '..', 'public', 'img', 'stack');
const FONT_PATH: string = join(import.meta.dir, '..', 'node_modules', '@fontsource-variable', 'archivo', 'files', 'archivo-latin-wght-normal.woff2');

/** One turn of the spark, in seconds: the GIF loops on it, and the 0.8 s flow fits it four times. */
const LOOP_SECONDS = 3.2;
const FPS = 60;
/** A GIF delay is a count of hundredths of a second, so 60 fps is not representable and the file would triple. */
const GIF_FPS = 20;

const fontFaceCss = `@font-face { font-family: 'Archivo Variable'; font-weight: 100 900; src: url(data:font/woff2;base64,${readFileSync(FONT_PATH).toString('base64')}) format('woff2'); }`;

/** The finished diagram with its spark and flow running, for the renderer to seek through. */
const withLoop = (still: string) => still.replace('</style>', `
.stk .stk-spark { display: inline; filter: drop-shadow(0 0 4px currentColor); animation: stk-current ${LOOP_SECONDS}s linear infinite; }
.stk .stk-flow { display: inline; animation: stk-flow 0.8s linear infinite; }
</style>`);

mkdirSync(OUTPUT_DIR, { recursive: true });

const browser = hasBrowser() && Bun.which('ffmpeg') ? await launchBrowser() : undefined;

for (const language of Object.keys(STACK_TEXT) as Language[]) {
    for (const theme of ['dark', 'light'] as const) {
        const name = `stewbeet-stack.${language}.${theme}`;
        const palette = STACK_PALETTES[theme];
        writeFileSync(join(OUTPUT_DIR, `${name}.svg`), stackDiagramSvg({ language, palette, autoplay: true, fontFaceCss }));
        if (!browser) continue;

        // Taken from a still copy, so a screenshot never catches the build-up halfway
        const still = stackDiagramSvg({ language, palette, autoplay: false, fontFaceCss });
        const page = { ...STACK_SIZE, scheme: theme };
        await renderPng(browser, { ...page, markup: still, scale: 2, path: join(OUTPUT_DIR, `${name}.png`) });
        if (theme !== 'dark') continue;
        await renderVideo(browser, {
            ...page, markup: withLoop(still), fps: FPS, seconds: LOOP_SECONDS, loops: 4,
            mp4: join(OUTPUT_DIR, `${name}.mp4`), gif: { path: join(OUTPUT_DIR, `${name}.gif`), fps: GIF_FPS },
        });
    }
}

await browser?.close();
console.log(browser ? `Stack diagrams written to ${OUTPUT_DIR}` : 'SVGs written; no Chrome, Edge or ffmpeg found, images skipped (set CHROME_PATH)');
