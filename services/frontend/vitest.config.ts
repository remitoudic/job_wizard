import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vitest/config';

export default defineConfig({
	plugins: [sveltekit()],
	// Without this, Svelte's server build is used and onMount never runs
	resolve: { conditions: ['browser'] },
	test: {
		setupFiles: ['./vitest-setup.ts'],
		environment: 'jsdom',
		include: ['src/**/*.{test,spec}.{js,ts}'],
		pool: 'threads'
	}
});
