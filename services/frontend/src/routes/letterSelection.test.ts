import { cleanup, screen } from '@testing-library/svelte';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { FakeEventSource, crewLetter, selectVersion, startGeneration } from '../test/letterPage';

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

vi.mock('$lib/api', async () => (await import('../test/apiMock')).apiMock());

describe('Primary letter', () => {
	beforeEach(async () => {
		await startGeneration();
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
		await selectVersion(1);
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
