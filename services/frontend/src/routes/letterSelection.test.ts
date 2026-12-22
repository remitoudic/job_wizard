import { cleanup, render, screen, waitFor, fireEvent } from '@testing-library/svelte';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import Page from './+page.svelte';
import { step } from '../stores/wizard';
import * as api from '$lib/api';

// The global setup only returns default texts. Use the English translations here.
vi.mock('svelte-i18n', async () => {
	const { readable, writable } = await import('svelte/store');
	const { default: en } = await import('$lib/i18n/locales/en.json');
	const translate = (key: string, options?: { default?: string }) => {
		const [group, name] = key.split('.');
		return (en as any)[group]?.[name] ?? options?.default ?? key;
	};
	return { _: readable(translate), t: readable(translate), locale: writable('en') };
});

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

	it('tells the user that letters are being compared', async () => {
		FakeEventSource.last.send({ status: 'generating', step: 'comparing', message: 'x' });
		expect(await screen.findByText(/Comparing it with the others/)).toBeInTheDocument();
	});

	it('recommends the chosen letter, not every CrewAI letter', async () => {
		FakeEventSource.last.send({
			status: 'completed',
			text: 'Best letter',
			source: 'Groq (a)',
			alternatives: [crewLetter]
		});
		await screen.findByText('Recommended');
		const select = await waitFor(() => {
			const element = document.querySelector('#version-select');
			expect(element).toBeTruthy();
			return element as HTMLSelectElement;
		});
		await fireEvent.change(select, { target: { value: '1' } });
		await screen.findByText('Letter from the crew');
		expect(screen.queryByText('Recommended')).not.toBeInTheDocument();
	});

	it('warns about claims that are not in the CV', async () => {
		FakeEventSource.last.send({
			status: 'completed',
			text: 'I led 40 people',
			source: 'Groq (a)',
			alternative_id: '1',
			unverified_facts: ['40', 'removed claim']
		});
		const warning = await screen.findByRole('alert');
		expect(warning).toHaveTextContent('40');
		expect(warning).not.toHaveTextContent('removed claim');
	});
});
