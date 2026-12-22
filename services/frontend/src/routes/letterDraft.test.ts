import { cleanup, fireEvent, render, screen } from '@testing-library/svelte';
import { get } from 'svelte/store';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import Page from './+page.svelte';
import { auth } from '../stores/auth';
import { step } from '../stores/wizard';
import { crewLetter, FakeEventSource, selectVersion, startGeneration } from '../test/letterPage';

vi.mock('$lib/api', async () => (await import('../test/apiMock')).apiMock());

const user = { id: 1, email: 'a@example.com', first_name: 'Ana' };

const refresh = () => {
	cleanup();
	step.set(1);
	render(Page, { props: { data: {} } } as any);
};

const finishLetter = async () => {
	const events = await startGeneration();
	events.send({
		status: 'completed',
		text: 'Best letter',
		source: 'Groq (a)',
		alternatives: [crewLetter]
	});
	await screen.findByText('Best letter');
};

describe('Draft on the page', () => {
	beforeEach(() => {
		vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true }));
	});

	afterEach(async () => {
		cleanup();
		await auth.logout();
		vi.unstubAllGlobals();
	});

	it('restores the letter, edits and job details after a refresh', async () => {
		await finishLetter();
		await selectVersion(1);
		await fireEvent.click(screen.getByTitle('Edit Letter Content'));
		await fireEvent.input(document.querySelector('textarea.h-96')!, {
			target: { value: 'My own words' }
		});
		await fireEvent.click(screen.getByText('Save Changes'));

		refresh();
		expect(await screen.findByRole('status')).toHaveTextContent('Engineer, Acme');
		await fireEvent.click(screen.getByText('Continue'));
		expect(await screen.findByText('My own words')).toBeInTheDocument();
		await selectVersion(0);
		expect(await screen.findByText('Best letter')).toBeInTheDocument();
		expect((document.querySelector('#header-company') as HTMLInputElement).value).toBe('Acme');
	});

	it('can be discarded', async () => {
		await finishLetter();
		refresh();
		await fireEvent.click(await screen.findByText('Delete draft'));
		expect(screen.queryByRole('status')).not.toBeInTheDocument();
		expect(localStorage.length).toBe(0);
	});

	it('asks before starting over', async () => {
		await finishLetter();
		const confirm = vi.fn().mockReturnValueOnce(false).mockReturnValueOnce(true);
		vi.stubGlobal('confirm', confirm);
		await fireEvent.click(screen.getByText('Start Over'));
		expect(screen.getByText('Best letter')).toBeInTheDocument();
		await fireEvent.click(screen.getByText('Start Over'));
		expect(get(step)).toBe(1);
		expect(localStorage.length).toBe(0);
	});

	it('ignores letters that arrive after starting over', async () => {
		const events = await startGeneration();
		events.send({ status: 'partial', text: 'Best letter', source: 'Groq (a)' });
		await screen.findByText('Best letter');
		vi.stubGlobal('confirm', () => true);
		await fireEvent.click(screen.getByText('Start Over'));
		expect(FakeEventSource.last.close).toHaveBeenCalled();
	});

	it('is deleted on logout, together with the letter on the page', async () => {
		auth.login('token', user);
		await finishLetter();
		expect(localStorage.length).toBe(1);
		await auth.logout();
		await vi.waitFor(() => expect(get(step)).toBe(1));
		expect(localStorage.length).toBe(0);
	});

	it('is not offered to another account', async () => {
		auth.login('token', user);
		await finishLetter();
		cleanup();
		auth.login('token', { id: 2, email: 'b@example.com' });
		refresh();
		expect(screen.queryByRole('status')).not.toBeInTheDocument();
		auth.login('token', user);
		expect(await screen.findByRole('status')).toBeInTheDocument();
	});
});
