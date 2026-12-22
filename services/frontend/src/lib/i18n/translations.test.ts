import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import de from './locales/de.json';
import en from './locales/en.json';
import fr from './locales/fr.json';
import { findUntranslated } from './untranslated';

const flatten = (texts: object): Record<string, string> =>
	Object.fromEntries(
		Object.entries(texts).flatMap(([group, entries]) =>
			Object.entries(entries as object).map(([key, text]) => [`${group}.${key}`, text])
		)
	);

/** Names, and placeholders that are part of the letter in the letter's own language. */
const NOT_TRANSLATED = new Set([
	'Vite a Job',
	'Vite a Job - AI Cover Letter Generator',
	'© 2026 Vite a Job.',
	'PDF',
	'British English',
	'Deutsch',
	'DIN 5008 · Bewerbungsschreiben',
	'Français',
	'Motivation · Format standard'
]);
const isLetterPlaceholder = (text: string) =>
	/^\[(Your Name|Date|Company|Role|Subject|Lieu et Date)\]$/.test(text);

const FILES = [
	'src/routes/+page.svelte',
	'src/routes/+layout.svelte',
	'src/lib/components/ContextPreview.svelte',
	'src/lib/components/JobMatch.svelte',
	'src/lib/components/Sidebar.svelte'
];

describe('Translations', () => {
	it.each([
		['German', de],
		['French', fr]
	])('%s has the same keys as English, and no empty texts', (_name, texts) => {
		const translated = flatten(texts);
		expect(Object.keys(translated).sort()).toEqual(Object.keys(flatten(en)).sort());
		expect(Object.values(translated).filter((text) => !text.trim())).toEqual([]);
	});

	it.each(FILES)('%s has no fixed texts', (file) => {
		const texts = findUntranslated(readFileSync(file, 'utf8'));
		expect(texts.filter((text) => !NOT_TRANSLATED.has(text) && !isLetterPlaceholder(text))).toEqual(
			[]
		);
	});

	it.each(FILES)('%s only uses keys that exist', (file) => {
		const keys = [...readFileSync(file, 'utf8').matchAll(/\$_\(\s*'([\w.]+)'/g)].map((m) => m[1]);
		const known = flatten(en);
		expect(keys.filter((key) => !(key in known))).toEqual([]);
	});

	it('finds fixed texts in markup, attributes and expressions', () => {
		const source = `<p title="Tip one">Plain {ok ? 'Yes please' : $_('a.b', { default: 'No' })}</p>`;
		expect(findUntranslated(source)).toEqual(['Tip one', 'Plain', 'Yes please']);
	});
});
