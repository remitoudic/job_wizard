import { describe, expect, it } from 'vitest';
import { editVersion, personalise, type LetterVersion } from './letterVersions';

const rawText = 'Dear team,\n\nI build things.\n\nSincerely,\n\n[Your Name]';
const letter: LetterVersion = { text: rawText, rawText, source: 'Groq' };

describe('personalise', () => {
	it('replaces the placeholder and follows later name changes', () => {
		const ana = personalise(letter, 'Ana $1 Lee');
		expect(ana.text).toContain('Sincerely,\n\nAna $1 Lee');
		expect(personalise(ana, 'Bo').text).toMatch(/Bo$/);
		expect(personalise(ana, '').text).toBe(rawText);
		expect(ana.rawText).toBe(rawText);
	});

	it('keeps edits and only replaces the name in the signature', () => {
		const ana = personalise(letter, 'Ana');
		const edited = editVersion(ana, ana.text.replace('I build', 'I, Ana, design'));
		const renamed = personalise(edited, 'Bo');
		expect(renamed.text).toContain('I, Ana, design things.');
		expect(renamed.text).toMatch(/Bo$/);
		expect(personalise(renamed, 'Cy').text).toMatch(/Cy$/);
		expect(personalise(edited, '').text).toBe(edited.text);
	});

	it('does not touch an edited letter when the user removed the name', () => {
		const edited = editVersion(personalise(letter, 'Ana'), 'My own text. Sincerely, me');
		expect(personalise(edited, 'Bo').text).toBe('My own text. Sincerely, me');
	});

	it('uses the sign-off when a letter has no placeholder', () => {
		const plain = { ...letter, rawText: 'Text.\n\nBest regards,\nSomeone' };
		expect(personalise(plain, 'Ana').text).toBe('Text.\n\nBest regards,\n\nAna');
	});

	it('never changes other words while a name is typed letter by letter', () => {
		const text = 'An Apple a day.';
		let edited = editVersion(personalise(letter, 'Ana'), text);
		for (const name of ['An', 'A', '', 'B', 'Bo']) edited = personalise(edited, name);
		expect(edited.text).toBe(text);

		edited = editVersion(personalise(letter, 'Ana'), `${text}\n\nAna`);
		for (const name of ['An', 'A', '', 'B', 'Bo']) edited = personalise(edited, name);
		expect(edited.text).toBe(`${text}\n\nBo`);
	});
});
