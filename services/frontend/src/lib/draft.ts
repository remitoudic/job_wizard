import { browser } from '$app/environment';

const KEY = 'letter-draft';
/** Drafts contain personal data, so they are not kept for long. */
export const DRAFT_MAX_AGE_MS = 24 * 60 * 60 * 1000;

/** Save the unfinished letter in this browser. `owner` is the account it belongs to. */
export function saveDraft(owner: string, data: object) {
	if (!browser) return;
	try {
		localStorage.setItem(KEY, JSON.stringify({ owner, savedAt: Date.now(), data }));
	} catch (e) {
		console.warn('Draft could not be saved:', e);
	}
}

/** Return the draft of this account. Expired and unreadable drafts are deleted. */
export function loadDraft(owner: string): any | null {
	if (!browser) return null;
	try {
		const draft = JSON.parse(localStorage.getItem(KEY) || 'null');
		if (!draft) return null;
		const age = Date.now() - draft.savedAt;
		if (!(age >= 0 && age < DRAFT_MAX_AGE_MS)) {
			clearDraft();
			return null;
		}
		return draft.owner === owner ? draft.data : null;
	} catch {
		clearDraft();
		return null;
	}
}

export function clearDraft() {
	if (!browser) return;
	try {
		localStorage.removeItem(KEY);
	} catch {} // Storage can be blocked by the browser
}
