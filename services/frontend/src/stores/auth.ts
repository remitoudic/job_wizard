import { writable } from 'svelte/store';
import { browser } from '$app/environment';
import { clearDraft } from '$lib/draft';

export interface User {
	id?: number;
	email: string;
	username?: string;
	first_name?: string;
	surname?: string;
	job_title?: string;
	linkedin_url?: string;
	portfolio_url?: string;
	website_url?: string;
	profile_picture_url?: string;

	street?: string;
	city?: string;
	postcode?: string;
	country?: string;

	phone?: string;
	is_superuser?: boolean;
	last_login?: string;
	preferred_language?: string;
}

interface AuthState {
	user: User | null;
	token: string | null;
	isAuthenticated: boolean;
}

const initialState: AuthState = {
	user: null,
	token: null,
	isAuthenticated: false
};

const createAuthStore = () => {
	const { subscribe, set, update } = writable<AuthState>(initialState);
	let pending: Promise<void> | null = null;

	async function loadUser() {
		if (!browser) return;
		// We no longer check localStorage for token.
		// We just try to fetch /me. If cookie is present, it will succeed.
		try {
			const apiUrl = import.meta.env.VITE_API_URL || '';
			const response = await fetch(`${apiUrl}/api/users/me`, {
				credentials: 'include'
			});

			if (response.ok) {
				const user = await response.json();
				// Note: token is null here in memory because it's in a cookie,
				// but isAuthenticated is true.
				set({ user, token: null, isAuthenticated: true });
			} else {
				set(initialState);
			}
		} catch (error) {
			set(initialState);
		}
	}

	return {
		subscribe,
		login: (token: string, user: User) => {
			// We still keep token in memory for current session state,
			// but we stop putting it in localStorage.
			set({ user, token, isAuthenticated: true });
		},
		logout: async () => {
			clearDraft();
			// Call backend logout to clear cookie
			try {
				const apiUrl = import.meta.env.VITE_API_URL || '';
				await fetch(`${apiUrl}/api/auth/logout`, {
					method: 'POST',
					credentials: 'include'
				});
			} catch (e) {
				console.error('Logout error:', e);
			}
			set(initialState);
		},
		/** Load the logged-in user. Calls at the same time share one request. */
		initialize: () => {
			pending ??= loadUser().finally(() => (pending = null));
			return pending;
		},
		updateUser: (user: User) => {
			update((state) => ({ ...state, user }));
		}
	};
};

export const auth = createAuthStore();
