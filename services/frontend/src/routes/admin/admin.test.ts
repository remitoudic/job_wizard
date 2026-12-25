import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { goto } from '$app/navigation';
import * as api from '$lib/api';
import { auth } from '../../stores/auth';
import Page from './+page.svelte';

vi.mock('$app/navigation', () => ({ goto: vi.fn() }));
vi.mock('$lib/api', () => ({
	getUsers: vi.fn(),
	createUser: vi.fn(),
	getDebugHealth: vi.fn()
}));

const admin = { id: 1, email: 'admin@example.com', first_name: 'Ada', is_superuser: true };
const never = () => new Promise<any>(() => {});

describe('Admin page', () => {
	beforeEach(() => {
		vi.mocked(goto).mockReset();
		vi.mocked(api.getUsers).mockReset().mockResolvedValue([admin]);
		vi.mocked(api.getDebugHealth).mockReset().mockImplementation(never);
		vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => admin }));
	});

	afterEach(async () => {
		cleanup();
		await auth.logout();
		vi.unstubAllGlobals();
	});

	it('shows the users while the health checks are still running', async () => {
		auth.login('token', admin);
		render(Page);
		expect(await screen.findByText('admin@example.com')).toBeInTheDocument();
		expect(api.getDebugHealth).toHaveBeenCalledTimes(1);
	});

	it('shows the users when the health checks fail', async () => {
		vi.mocked(api.getDebugHealth).mockRejectedValue(new Error('down'));
		auth.login('token', admin);
		render(Page);
		expect(await screen.findByText('admin@example.com')).toBeInTheDocument();
		expect(screen.queryByText('Failed to load users')).not.toBeInTheDocument();
	});

	it('does not start the health checks twice', async () => {
		auth.login('token', admin);
		render(Page);
		await screen.findByText('admin@example.com');
		await fireEvent.click(screen.getByText('System Health'));
		expect(api.getDebugHealth).toHaveBeenCalledTimes(1);
	});

	it('waits for a slow login check and shares its request', async () => {
		let answer = (_response: any) => {};
		const request = vi.fn().mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
		request.mockResolvedValue({ ok: true });
		vi.stubGlobal('fetch', request);
		render(Page);
		auth.initialize(); // The layout does this at the same time
		await new Promise((resolve) => setTimeout(resolve, 700));
		expect(goto).not.toHaveBeenCalled();
		answer({ ok: true, json: async () => admin });
		expect(await screen.findByText('admin@example.com')).toBeInTheDocument();
		expect(request).toHaveBeenCalledTimes(1);
	});

	it('sends other users to the start page', async () => {
		vi.mocked(fetch).mockResolvedValue({ ok: false } as any);
		render(Page);
		await waitFor(() => expect(goto).toHaveBeenCalledWith('/'));
		expect(api.getUsers).not.toHaveBeenCalled();
	});
});
