import { cleanup, render, screen, waitFor, fireEvent } from '@testing-library/svelte';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import Page from './+page.svelte';
import { step } from '../stores/wizard';
import * as api from '$lib/api';

vi.mock('$lib/api', () => ({
	getAlternativeCoverLetter: vi.fn(),
	parseJobUrl: vi.fn(),
	generateCoverLetter: vi.fn(),
	generatePdf: vi.fn(),
	uploadContext: vi.fn(),
	uploadImage: vi.fn(),
	saveApplication: vi.fn(),
	checkDuplicateApplication: vi
		.fn()
		.mockResolvedValue({ is_duplicate: false, existing_application: null }),
	getUserCVs: vi.fn().mockResolvedValue([]),
	API_URL: 'http://test'
}));

class FakeEventSource {
	static last: FakeEventSource;
	onmessage: ((event: { data: string }) => void) | null = null;
	onerror: ((event: unknown) => void) | null = null;
	close = vi.fn();
	constructor() {
		FakeEventSource.last = this;
	}
	send(data: object) {
		this.onmessage?.({ data: JSON.stringify(data) });
	}
}

const crewLetter = { text: 'Letter from the crew', source: 'CrewAI Agency', status: 'completed' };

describe('Primary letter', () => {
	beforeEach(async () => {
		vi.stubGlobal('EventSource', FakeEventSource);
		vi.mocked(api.parseJobUrl).mockResolvedValue({
			title: 'Engineer',
			company: 'Acme',
			description: 'Job',
			requirements: [],
			url: 'http://test'
		});
		vi.mocked(api.generateCoverLetter).mockResolvedValue({ job_id: 'job' });
		vi.mocked(api.getAlternativeCoverLetter).mockResolvedValue({
			status: 'completed',
			alternatives: [crewLetter]
		} as any);

		step.set(1);
		render(Page, { props: { data: {} } } as any);
		await fireEvent.input(screen.getByPlaceholderText(/linkedin\.com\/jobs/i), {
			target: { value: 'https://linkedin.com/jobs/123' }
		});
		// Parsing the job also starts the generation
		await fireEvent.click(screen.getByText('Next Step'));
		await waitFor(() => expect(FakeEventSource.last?.onmessage).toBeTruthy());
	});

	afterEach(() => {
		cleanup();
		vi.unstubAllGlobals();
		(FakeEventSource as any).last = undefined;
	});

	it('stays selected when a CrewAI alternative arrives later', async () => {
		const events = FakeEventSource.last;
		events.send({
			status: 'partial',
			text: 'Best letter',
			source: 'Groq (a)',
			alternative_id: '1'
		});
		await screen.findByText('Best letter');

		events.send({ ...crewLetter, status: 'alternative_ready' });
		await screen.findByRole('option', { name: /crewai/i });
		expect(screen.getByText('Best letter')).toBeInTheDocument();
		expect(screen.queryByText('Letter from the crew')).not.toBeInTheDocument();
	});

	it('is shown first when all letters arrive in one event', async () => {
		FakeEventSource.last.send({
			status: 'completed',
			text: 'Best letter',
			source: 'Groq (a)',
			alternative_id: '1',
			alternatives: [crewLetter]
		});
		await screen.findByText('Best letter');
		const options = await screen.findAllByRole('option', { name: /groq|crewai/i });
		expect(options[0]).toHaveTextContent(/groq/i);
	});
});
