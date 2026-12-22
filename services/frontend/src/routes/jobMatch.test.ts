import { cleanup, fireEvent, screen } from '@testing-library/svelte';
import { afterEach, describe, expect, it, vi } from 'vitest';
import * as api from '$lib/api';
import { auth } from '../stores/auth';
import { startGeneration } from '../test/letterPage';

vi.mock('$lib/api', async () => (await import('../test/apiMock')).apiMock());

const showLetter = async (withCV = true) => {
	vi.mocked(api.getUserCVs).mockResolvedValue(
		withCV ? ([{ id: 1, is_active: true, cv_data: 'My CV' }] as any) : []
	);
	if (withCV) auth.login('token', { id: 1, email: 'a@example.com' });
	const events = await startGeneration();
	events.send({ status: 'completed', text: 'Best letter', source: 'Groq (a)' });
	await screen.findByText('Best letter');
};

describe('Job match', () => {
	afterEach(async () => {
		cleanup();
		await auth.logout();
		vi.unstubAllGlobals();
	});

	it('shows evidence and names missing requirements neutrally', async () => {
		await showLetter();
		expect(api.matchJob).not.toHaveBeenCalled();
		vi.mocked(api.matchJob).mockResolvedValue({
			matches: [
				{ requirement: 'Kafka', evidence: 'Kafka pipeline at Northwind' },
				{ requirement: 'Go', evidence: null }
			]
		});
		await fireEvent.click(screen.getByText('Compare'));
		expect(await screen.findByText('Kafka pipeline at Northwind')).toBeInTheDocument();
		expect(screen.getAllByText('Not found in your CV')).toHaveLength(1);
		expect(api.matchJob).toHaveBeenCalledWith({ job_description: 'Job', context_text: 'My CV' });
	});

	it('does not affect the letter when the comparison fails', async () => {
		await showLetter();
		vi.mocked(api.matchJob).mockRejectedValue(new Error('x'));
		await fireEvent.click(screen.getByText('Compare'));
		expect(await screen.findByRole('alert')).toHaveTextContent('not available');
		expect(screen.getByText('Best letter')).toBeInTheDocument();
		expect(screen.getByText('Compare')).not.toBeDisabled();
	});

	it('is hidden without a CV', async () => {
		await showLetter(false);
		expect(screen.queryByText('Compare')).not.toBeInTheDocument();
	});
});
