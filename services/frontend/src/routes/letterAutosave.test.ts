import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import * as api from '$lib/api';
import Page from './+page.svelte';
import { auth } from '../stores/auth';
import { step } from '../stores/wizard';
import { startGeneration } from '../test/letterPage';

vi.mock('$lib/api', async () => (await import('../test/apiMock')).apiMock());

const draft = () => localStorage.getItem('letter-draft');
const openEditor = () => fireEvent.click(screen.getByTitle('Edit Letter Content'));
const type = (text: string) =>
	fireEvent.input(document.querySelector('textarea.h-96')!, { target: { value: text } });
const download = async () => fireEvent.click(await screen.findByText('Download as PDF'));
const pdfTexts = () =>
	vi.mocked(api.generatePdf).mock.calls.map(([request]) => request.cover_letter);

describe('Editor autosave', () => {
	let click: ReturnType<typeof vi.spyOn>;

	beforeEach(async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn().mockResolvedValue({ ok: true, blob: async () => new Blob(['pdf']) })
		);
		window.URL.createObjectURL = vi.fn(() => 'blob:pdf');
		window.URL.revokeObjectURL = vi.fn();
		click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
		vi.mocked(api.saveApplication).mockReset();
		vi.mocked(api.generatePdf)
			.mockReset()
			.mockResolvedValue({ url: '/api/download/a.pdf' } as any);
		const events = await startGeneration();
		events.send({ status: 'completed', text: 'Best letter', source: 'Groq (a)' });
		await screen.findByText('Best letter');
	});

	afterEach(async () => {
		cleanup();
		await auth.logout();
		click.mockRestore();
		vi.unstubAllGlobals();
	});

	it('puts text from the open editor into the PDF and finishes the letter', async () => {
		await openEditor();
		await type('My own words');
		await download();
		await waitFor(() => expect(draft()).toBeNull());
		expect(pdfTexts()).toEqual(['My own words']);
		expect(document.querySelector('textarea.h-96')).toBeNull();
		expect(screen.getByText('My own words')).toBeInTheDocument();
	});

	it('puts text from the open editor into the history', async () => {
		auth.login('token', { id: 1, email: 'a@example.com' });
		await openEditor();
		await type('My own words');
		await download();
		await waitFor(() => expect(api.saveApplication).toHaveBeenCalled());
		const saved = vi.mocked(api.saveApplication).mock.calls[0][0] as any;
		expect(saved.cover_letter_body).toBe('My own words');
	});

	it('keeps typed text after a refresh', async () => {
		await openEditor();
		await type('My own words');
		cleanup();
		step.set(1);
		render(Page, { props: { data: {} } } as any);
		await fireEvent.click(await screen.findByText('Continue'));
		expect(await screen.findByText('My own words')).toBeInTheDocument();
	});

	it('keeps a downloaded letter finished when nothing was changed', async () => {
		await download();
		await waitFor(() => expect(draft()).toBeNull());
		await openEditor();
		expect(draft()).toBeNull();
		await fireEvent.click(screen.getByText('Done'));
		expect(draft()).toBeNull();
		expect(screen.getByText('Download PDF')).toBeInTheDocument();
	});

	it('creates a new PDF when the text changes after a download', async () => {
		await download();
		await screen.findByText('Download PDF');
		await openEditor();
		await type('My own words');
		expect(screen.queryByText('Download PDF')).not.toBeInTheDocument();
		await download();
		await waitFor(() => expect(pdfTexts()).toEqual(['Best letter', 'My own words']));
	});

	it('does not offer the PDF again when the text changed while it was created', async () => {
		let finish = (_result: any) => {};
		vi.mocked(api.generatePdf).mockReturnValue(new Promise((resolve) => (finish = resolve)));
		await download();
		await openEditor();
		await type('Later words');
		finish({ url: '/api/download/a.pdf' });
		await waitFor(() => expect(click).toHaveBeenCalled());
		expect(await screen.findByText('Download as PDF')).toBeInTheDocument();
		expect(screen.queryByText('Download PDF')).not.toBeInTheDocument();
		expect(draft()).toContain('Later words');
	});

	it('is finished again when changes after a download are undone', async () => {
		await download();
		await waitFor(() => expect(draft()).toBeNull());
		await openEditor();
		await type('My own words');
		expect(draft()).toContain('My own words');
		await fireEvent.click(screen.getByText('Undo changes'));
		expect((document.querySelector('textarea.h-96') as HTMLTextAreaElement).value).toBe(
			'Best letter'
		);
		expect(draft()).toBeNull();
	});

	it('stays open when the user clears the text, and never keeps an empty letter', async () => {
		await openEditor();
		await type('');
		expect(document.querySelector('textarea.h-96')).toBeInTheDocument();
		expect(screen.getByText('Download as PDF').closest('button')).toBeDisabled();
		await type('New words');
		await type('');
		await fireEvent.click(screen.getByText('Done'));
		expect(await screen.findByText('Best letter')).toBeInTheDocument();
	});
});
