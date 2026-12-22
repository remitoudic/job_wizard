import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { get } from 'svelte/store';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import * as api from '$lib/api';
import Page from './+page.svelte';
import { step } from '../stores/wizard';
import { FakeEventSource, job } from '../test/letterPage';

vi.mock('$lib/api', async () => (await import('../test/apiMock')).apiMock());

const type = (selector: string, value: string) =>
	fireEvent.input(document.querySelector(selector)!, { target: { value } });
const generate = async () =>
	fireEvent.click(await screen.findByRole('button', { name: 'Generate Cover Letter' }));
const enterUrl = async (url: string) => {
	await type('input[type=url]', url);
	await fireEvent.click(screen.getByText('Next Step'));
	await waitFor(() => expect(get(step)).toBe(2));
};
const enterManually = async (title: string) => {
	await screen.findByText('Next Step');
	const button = screen.queryByText('Enter manually');
	if (button) await fireEvent.click(button);
	await fireEvent.input(screen.getByPlaceholderText('e.g. Senior Software Engineer'), {
		target: { value: title }
	});
	await fireEvent.input(screen.getByPlaceholderText('e.g. Acme Corp'), {
		target: { value: 'Acme' }
	});
	await fireEvent.input(screen.getByPlaceholderText('Paste the full job description here...'), {
		target: { value: 'Work' }
	});
	await fireEvent.click(screen.getByText('Next Step'));
};
const finish = async (text: string) => {
	await waitFor(() => expect(FakeEventSource.last?.onmessage).toBeTruthy());
	FakeEventSource.last.send({ status: 'completed', text, source: 'Groq (a)' });
};

describe('Generation', () => {
	beforeEach(() => {
		localStorage.clear();
		vi.stubGlobal('EventSource', FakeEventSource);
		vi.mocked(api.parseJobUrl).mockImplementation(async () => ({ ...job }));
		vi.mocked(api.generateCoverLetter).mockReset().mockResolvedValue({ job_id: 'job' });
		step.set(1);
		render(Page, { props: { data: {} } } as any);
	});

	afterEach(() => {
		cleanup();
		(FakeEventSource as any).last = undefined;
		vi.unstubAllGlobals();
	});

	it('waits for the user and uses the changes from the review', async () => {
		await enterUrl('https://example.com/1');
		expect(api.generateCoverLetter).not.toHaveBeenCalled();
		await type('#edit-role', 'Lead Engineer');
		await type('#edit-company', 'Acme Labs');
		await type('#edit-job-description', 'Changed description');
		await generate();
		expect(api.generateCoverLetter).toHaveBeenCalledTimes(1);
		const request = vi.mocked(api.generateCoverLetter).mock.calls[0][0];
		expect(request.job_description).toMatchObject({
			title: 'Lead Engineer',
			company: 'Acme Labs',
			description: 'Changed description'
		});
	});

	it('locks the details while the letter is being written', async () => {
		await enterUrl('https://example.com/1');
		await generate();
		await waitFor(() => expect(document.querySelector('#edit-role')).toBeDisabled());
		expect(document.querySelector('#edit-job-description')).toBeDisabled();
	});

	it('does not move a user who went back to the first step', async () => {
		await enterUrl('https://example.com/1');
		await generate();
		step.set(1);
		await finish('First letter');
		await waitFor(() => expect(localStorage.getItem('letter-draft')).toContain('First letter'));
		expect(get(step)).toBe(1);
	});

	it('also waits for the user with manual input', async () => {
		await enterManually('Engineer');
		await screen.findByRole('button', { name: 'Generate Cover Letter' });
		expect(api.generateCoverLetter).not.toHaveBeenCalled();
	});

	it('never shows the old letter for another job', async () => {
		await enterManually('Engineer');
		await generate();
		await finish('First letter');
		await screen.findByText('First letter');

		step.set(1);
		await enterManually('Engineer');
		expect(await screen.findByText('Review Draft')).toBeInTheDocument();
		step.set(1);
		await enterManually('Designer');
		await screen.findByRole('button', { name: 'Generate Cover Letter' });
		expect(screen.queryByText('Review Draft')).not.toBeInTheDocument();
	});
});
