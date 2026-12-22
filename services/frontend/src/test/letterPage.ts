import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { expect, vi } from 'vitest';
import Page from '../routes/+page.svelte';
import { step } from '../stores/wizard';
import * as api from '$lib/api';

/** Stands in for the browser's event connection. Tests send events with `send()`. */
export class FakeEventSource {
	static last: FakeEventSource;
	static all: FakeEventSource[] = [];
	readyState = 1;
	onopen: (() => void) | null = null;
	onmessage: ((event: { data: string }) => void) | null = null;
	onerror: ((event: unknown) => void) | null = null;
	close = vi.fn();
	constructor(public url: string) {
		FakeEventSource.last = this;
		FakeEventSource.all.push(this);
	}
	send(data: object) {
		this.onmessage?.({ data: JSON.stringify(data) });
	}
}

export const crewLetter = {
	text: 'Letter from the crew',
	source: 'CrewAI Agency',
	status: 'completed'
};

export const job = {
	title: 'Engineer',
	company: 'Acme',
	description: 'Job',
	requirements: [],
	url: 'http://test'
};

/** Open the page and start writing a letter. The caller must mock `$lib/api`. */
export async function startGeneration(): Promise<FakeEventSource> {
	vi.stubGlobal('EventSource', FakeEventSource);
	vi.mocked(api.parseJobUrl).mockResolvedValue(job);
	vi.mocked(api.generateCoverLetter).mockResolvedValue({ job_id: 'job' });
	vi.mocked(api.getAlternativeCoverLetter).mockResolvedValue({
		status: 'completed',
		alternatives: [crewLetter]
	} as any);
	localStorage.clear();
	step.set(1);
	render(Page, { props: { data: {} } } as any);
	await fireEvent.input(screen.getByPlaceholderText(/linkedin\.com\/jobs/i), {
		target: { value: 'https://linkedin.com/jobs/123' }
	});
	await fireEvent.click(screen.getByText('Next Step'));
	await fireEvent.click(await screen.findByRole('button', { name: 'Generate Cover Letter' }));
	await waitFor(() => expect(FakeEventSource.last?.onmessage).toBeTruthy());
	return FakeEventSource.last;
}

export async function selectVersion(index: number) {
	const select = await waitFor(() => {
		const element = document.querySelector('#version-select');
		expect(element).toBeTruthy();
		return element as HTMLSelectElement;
	});
	await fireEvent.change(select, { target: { value: String(index) } });
}
