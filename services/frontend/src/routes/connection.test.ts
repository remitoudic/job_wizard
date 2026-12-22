import { cleanup, fireEvent, screen } from '@testing-library/svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import * as api from '$lib/api';
import { LOST_AFTER_MS } from '$lib/jobEvents';
import { crewLetter, FakeEventSource, startGeneration } from '../test/letterPage';

vi.mock('$lib/api', async () => (await import('../test/apiMock')).apiMock());

describe('Connection during generation', () => {
	let events: FakeEventSource;

	beforeEach(async () => {
		FakeEventSource.all = [];
		events = await startGeneration();
		vi.mocked(api.generateCoverLetter).mockClear();
		vi.useFakeTimers();
	});

	afterEach(() => {
		vi.useRealTimers();
		cleanup();
		vi.unstubAllGlobals();
	});

	const loseConnection = () => vi.advanceTimersByTimeAsync(LOST_AFTER_MS + 100);

	it('recovers from a short drop without an error', async () => {
		events.onerror?.({});
		await vi.advanceTimersByTimeAsync(1000);
		expect(screen.getByRole('status')).toHaveTextContent('Reconnecting');
		events.onopen?.();
		await loseConnection();
		expect(screen.queryByRole('status')).not.toBeInTheDocument();
		expect(screen.queryByRole('alert')).not.toBeInTheDocument();
	});

	it('connects again when the browser gives up', async () => {
		events.readyState = 2;
		events.onerror?.({});
		await vi.advanceTimersByTimeAsync(3000);
		expect(FakeEventSource.all).toHaveLength(2);
		FakeEventSource.last.send({ status: 'completed', text: 'Best letter', source: 'Groq (a)' });
		await vi.advanceTimersByTimeAsync(100);
		expect(screen.getByText('Best letter')).toBeInTheDocument();
	});

	it('ends loading after a lasting outage, and Retry shows the finished letter', async () => {
		events.onerror?.({});
		await loseConnection();
		expect(screen.getByRole('alert')).toHaveTextContent('Connection lost');
		expect(events.close).toHaveBeenCalled();
		expect(screen.queryByText('Crafting Your Letter...')).not.toBeInTheDocument();

		await fireEvent.click(screen.getByText('Retry'));
		expect(FakeEventSource.last.url).toBe(events.url);
		expect(api.generateCoverLetter).not.toHaveBeenCalled();
		// The server replays only the last event of the finished job
		FakeEventSource.last.send({
			...crewLetter,
			alternatives: [crewLetter],
			primary: { text: 'Best letter', source: 'Groq (a)', alternative_id: '1' }
		});
		await vi.advanceTimersByTimeAsync(100);
		expect(screen.getByText('Best letter')).toBeInTheDocument();
		expect(document.querySelectorAll('#version-select option')).toHaveLength(2);
		expect(screen.queryByRole('alert')).not.toBeInTheDocument();
	});

	it('does not overwrite edits when an event is sent again', async () => {
		const partial = { status: 'partial', text: 'Best letter', source: 'Groq (a)' };
		events.send(partial);
		await vi.advanceTimersByTimeAsync(100);
		await fireEvent.click(screen.getByTitle('Edit Letter Content'));
		await fireEvent.input(document.querySelector('textarea.h-96')!, {
			target: { value: 'My own words' }
		});
		await fireEvent.click(screen.getByText('Save Changes'));
		events.send(partial);
		await vi.advanceTimersByTimeAsync(100);
		expect(screen.getByText('My own words')).toBeInTheDocument();
	});
});
