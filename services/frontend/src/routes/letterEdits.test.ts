import { cleanup, fireEvent, screen, waitFor } from '@testing-library/svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import * as api from '$lib/api';
import { auth } from '../stores/auth';
import { crewLetter, selectVersion, startGeneration } from '../test/letterPage';

vi.mock('$lib/api', async () => (await import('../test/apiMock')).apiMock());

const edit = async (text: string) => {
	await fireEvent.click(screen.getByTitle('Edit Letter Content'));
	await fireEvent.input(document.querySelector('textarea.h-96')!, { target: { value: text } });
};

describe('Letter edits', () => {
	beforeEach(async () => {
		const events = await startGeneration();
		events.send({
			status: 'completed',
			text: 'Best letter\n\n[Your Name]',
			source: 'Groq (a)',
			alternatives: [crewLetter]
		});
		await screen.findByText('Best letter');
	});

	afterEach(() => {
		cleanup();
		auth.logout();
		vi.unstubAllGlobals();
	});

	it('survive switching to another version and back', async () => {
		await edit('My own words');
		await fireEvent.click(screen.getByText('Done'));
		await selectVersion(1);
		await screen.findByText('Letter from the crew');
		await selectVersion(0);
		expect(await screen.findByText('My own words')).toBeInTheDocument();
	});

	it('are kept when the editor is still open while switching', async () => {
		await edit('Unsaved words');
		await selectVersion(1);
		await screen.findByText('Letter from the crew');
		await selectVersion(0);
		expect(await screen.findByText('Unsaved words')).toBeInTheDocument();
	});

	it('can be undone', async () => {
		await edit('Unwanted words');
		await fireEvent.click(screen.getByText('Undo changes'));
		await fireEvent.click(screen.getByText('Done'));
		expect(await screen.findByText('Best letter')).toBeInTheDocument();
		expect(screen.queryByText('Unwanted words')).not.toBeInTheDocument();
	});

	it('are saved next to the original text', async () => {
		vi.mocked(api.generatePdf).mockResolvedValue({ url: '' } as any);
		await edit('My own words');
		await fireEvent.click(screen.getByText('Done'));
		auth.login('token', { email: 'a@example.com' });
		await fireEvent.click(await screen.findByText('Download as PDF'));
		await waitFor(() => expect(api.saveApplication).toHaveBeenCalled());
		const saved = vi.mocked(api.saveApplication).mock.calls[0][0] as any;
		expect(saved.cover_letter_body).toBe('My own words');
		expect(saved.generated_letters[0].letter).toBe('Best letter\n\n[Your Name]');
	});

	it('stay when the name changes, and every version gets the new name', async () => {
		await edit('My own words\n\n[Your Name]');
		await fireEvent.click(screen.getByText('Done'));
		await fireEvent.input(document.querySelector('#header-firstname')!, {
			target: { value: 'Ana' }
		});
		expect(await screen.findByText('My own words')).toBeInTheDocument();
		await selectVersion(1);
		await selectVersion(0);
		expect(await screen.findByText('My own words')).toBeInTheDocument();
		expect(screen.queryByText('[Your Name]')).not.toBeInTheDocument();
	});
});
