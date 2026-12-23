import { cleanup, fireEvent, screen, waitFor } from '@testing-library/svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import * as api from '$lib/api';
import { auth } from '../stores/auth';
import { crewLetter, startGeneration } from '../test/letterPage';

vi.mock('$lib/api', async () => (await import('../test/apiMock')).apiMock());

const draft = () => localStorage.getItem('letter-draft');
const response = { ok: true, blob: async () => new Blob(['pdf']) };

const finishLetter = async () => {
	const events = await startGeneration();
	events.send({ status: 'partial', text: 'Best letter', source: 'Groq (a)' });
	await screen.findByText('Best letter');
	expect(draft()).toContain('Best letter');
	return events;
};

const download = () => fireEvent.click(screen.getByText('Download as PDF'));

describe('Downloaded letter', () => {
	let click: ReturnType<typeof vi.spyOn>;

	beforeEach(() => {
		vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response));
		vi.stubGlobal('open', vi.fn());
		window.URL.createObjectURL = vi.fn(() => 'blob:pdf');
		window.URL.revokeObjectURL = vi.fn();
		click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
		vi.mocked(api.generatePdf).mockResolvedValue({ url: '/api/download/a.pdf' } as any);
		vi.mocked(api.saveApplication).mockReset();
	});

	afterEach(async () => {
		cleanup();
		await auth.logout();
		click.mockRestore();
		vi.unstubAllGlobals();
	});

	it('is no longer a draft, but stays on the page', async () => {
		await finishLetter();
		await download();
		await waitFor(() => expect(draft()).toBeNull());
		expect(click).toHaveBeenCalled();
		expect(screen.getByText('Best letter')).toBeInTheDocument();
	});

	it('becomes a draft again while the user edits it', async () => {
		await finishLetter();
		await download();
		await waitFor(() => expect(draft()).toBeNull());
		await fireEvent.click(screen.getByTitle('Edit Letter Content'));
		await fireEvent.input(document.querySelector('textarea.h-96')!, {
			target: { value: 'My own words' }
		});
		expect(draft()).toContain('My own words');
	});

	it('becomes a draft again when the header changes', async () => {
		await finishLetter();
		await download();
		await waitFor(() => expect(draft()).toBeNull());
		await fireEvent.input(document.querySelector('#header-company')!, {
			target: { value: 'Other Company' }
		});
		expect(draft()).toContain('Other Company');
	});

	it('stays finished when another version arrives', async () => {
		const events = await finishLetter();
		await download();
		await waitFor(() => expect(draft()).toBeNull());
		events.send({
			status: 'completed',
			text: 'Best letter',
			source: 'Groq (a)',
			alternatives: [crewLetter]
		});
		await waitFor(() => expect(document.querySelector('#version-select')).toBeTruthy());
		expect(draft()).toBeNull();
	});

	it('stays a draft when the download fails', async () => {
		await finishLetter();
		vi.mocked(fetch).mockResolvedValue({ ok: false, status: 500, statusText: 'Error' } as any);
		await download();
		await waitFor(() => expect(window.open).toHaveBeenCalled());
		expect(draft()).toContain('Best letter');
	});

	it('stays a draft when it could not be saved to the history', async () => {
		auth.login('token', { id: 1, email: 'a@example.com', first_name: 'Ana' });
		await finishLetter();
		vi.mocked(api.saveApplication).mockRejectedValue(new Error('offline'));
		await download();
		await waitFor(() => expect(click).toHaveBeenCalled());
		await screen.findByText(/could not be saved to your history/);
		expect(draft()).toContain('Best letter');
	});
});
