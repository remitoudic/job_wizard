import { vi } from 'vitest';

/** Use with `vi.mock('$lib/api', async () => (await import('../test/apiMock')).apiMock())`. */
export const apiMock = () => ({
	getAlternativeCoverLetter: vi.fn(),
	parseJobUrl: vi.fn(),
	generateCoverLetter: vi.fn(),
	generatePdf: vi.fn(),
	rewriteLetter: vi.fn(),
	matchJob: vi.fn(),
	uploadContext: vi.fn(),
	uploadImage: vi.fn(),
	saveApplication: vi.fn(),
	checkDuplicateApplication: vi
		.fn()
		.mockResolvedValue({ is_duplicate: false, existing_application: null }),
	getUserCVs: vi.fn().mockResolvedValue([]),
	API_URL: 'http://test'
});
