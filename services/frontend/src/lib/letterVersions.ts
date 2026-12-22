export interface LetterVersion {
	/** What the user sees: personalised and possibly edited. */
	text: string;
	/** The model's original text. Never changed, so edits can be compared with it. */
	rawText: string;
	source: string;
	status?: string;
	unverifiedFacts?: string[];
	isEdited?: boolean;
	/** The name that was put into `text`, so it can be replaced later. */
	appliedName?: string;
}

const PLACEHOLDER = /\[?Your Name\]?/gi;

/** Replace the last whole-word match, which is the one in the signature. */
function replaceLastName(text: string, previous: string, name: string): string {
	const escaped = previous.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
	const matches = [...text.matchAll(new RegExp(`(?<!\\p{L})${escaped}(?!\\p{L})`, 'gu'))];
	const position = matches.at(-1)?.index;
	if (position === undefined) return text;
	return text.slice(0, position) + name + text.slice(position + previous.length);
}

/** Put the user's name into a letter without losing the user's edits. */
export function personalise(version: LetterVersion, name: string): LetterVersion {
	const base = version.isEdited ? version.text : version.rawText;
	if (!name) return version.isEdited ? version : { ...version, text: base, appliedName: undefined };

	// Function replacements keep characters such as "$" in names intact
	let text = base.replace(PLACEHOLDER, () => name);
	if (version.isEdited) {
		if (text === base && version.appliedName) {
			text = replaceLastName(base, version.appliedName, name);
		}
		// Unchanged text means that the name is no longer in the letter
		if (text === base && version.appliedName !== name)
			return { ...version, appliedName: undefined };
	} else if (text === base) {
		// Letters without a placeholder: replace what follows the sign-off
		text = text.replace(
			/(Sincerely,|Best regards,)\s+[\s\S]+?$/i,
			(_match, signOff) => `${signOff}\n\n${name}`
		);
	}
	return { ...version, text, appliedName: name };
}

/** Store the user's own text for a version. */
export function editVersion(version: LetterVersion, text: string): LetterVersion {
	return { ...version, text, isEdited: true };
}
