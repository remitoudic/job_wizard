import { cleanup, fireEvent, screen, waitFor } from '@testing-library/svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import * as api from '$lib/api';
import { crewLetter, selectVersion, startGeneration } from '../test/letterPage';

vi.mock('$lib/api', async () => (await import('../test/apiMock')).apiMock());

const long = 'I build reliable data systems for logistics teams across several countries.';
const letter = `Dear team,\n\n${long}\n\nSincerely,\n\n[Your Name]`;

describe('Quick rewrites', () => {
	beforeEach(async () => {
		const events = await startGeneration();
		events.send({
			status: 'completed',
			text: letter,
			source: 'Groq (a)',
			alternatives: [crewLetter]
		});
		await screen.findByText(long);
	});

	afterEach(() => {
		cleanup();
		vi.unstubAllGlobals();
	});

	it('replaces the text, shows new claims, survives switching and can be undone', async () => {
		vi.mocked(api.rewriteLetter).mockResolvedValue({
			text: letter.replace(long, 'I saved 77% of costs.'),
			source: 'groq',
			unverified_facts: ['77%']
		});
		await fireEvent.click(screen.getByText('Shorter'));
		expect(await screen.findByText('I saved 77% of costs.')).toBeInTheDocument();
		expect(vi.mocked(api.rewriteLetter).mock.calls[0][0]).toMatchObject({
			text: letter,
			action: 'shorter',
			company: 'Acme'
		});
		expect(screen.getByRole('alert')).toHaveTextContent('77%');

		await selectVersion(1);
		expect(screen.queryByText('Undo')).not.toBeInTheDocument();
		await selectVersion(0);
		await fireEvent.click(await screen.findByText('Undo'));
		expect(await screen.findByText(long)).toBeInTheDocument();
		expect(screen.queryByText('Undo')).not.toBeInTheDocument();
		expect(screen.queryByRole('alert')).not.toBeInTheDocument();
	});

	it('offers paragraphs only for the body and sends their position', async () => {
		vi.mocked(api.rewriteLetter).mockResolvedValue({
			text: letter,
			source: 'groq',
			unverified_facts: []
		});
		const buttons = screen.getAllByText('Rewrite this paragraph');
		expect(buttons).toHaveLength(1);
		await fireEvent.click(buttons[0]);
		expect(vi.mocked(api.rewriteLetter)).toHaveBeenLastCalledWith(
			expect.objectContaining({ action: 'paragraph', paragraph_index: 1 })
		);
	});

	it('keeps the letter when rewriting fails', async () => {
		vi.mocked(api.rewriteLetter).mockRejectedValue(new Error('x'));
		await fireEvent.click(screen.getByText('More formal'));
		expect(await screen.findByRole('alert')).toHaveTextContent('Your letter is unchanged');
		expect(screen.getByText(long)).toBeInTheDocument();
		await waitFor(() => expect(screen.getByText('More formal')).not.toBeDisabled());
	});
});
