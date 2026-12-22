import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { clearDraft, DRAFT_MAX_AGE_MS, loadDraft, saveDraft } from './draft';

describe('Draft', () => {
	beforeEach(() => vi.useFakeTimers());
	afterEach(() => {
		vi.useRealTimers();
		localStorage.clear();
	});

	it('is only returned to its owner', () => {
		saveDraft('user-1', { coverLetter: 'Text' });
		expect(loadDraft('user-2')).toBeNull();
		expect(loadDraft('anonymous')).toBeNull();
		expect(loadDraft('user-1')).toEqual({ coverLetter: 'Text' });
	});

	it('is deleted when it expires, whoever opens the page', () => {
		saveDraft('user-1', {});
		vi.advanceTimersByTime(DRAFT_MAX_AGE_MS);
		expect(loadDraft('user-2')).toBeNull();
		expect(localStorage.length).toBe(0);
	});

	it('is deleted when it is unreadable or cleared', () => {
		localStorage.setItem('letter-draft', '{broken');
		expect(loadDraft('user-1')).toBeNull();
		expect(localStorage.length).toBe(0);
		saveDraft('user-1', {});
		clearDraft();
		expect(localStorage.length).toBe(0);
	});
});
