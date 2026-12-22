<script lang="ts">
	import { _ } from 'svelte-i18n';
	import { matchJob, type RequirementMatch } from '$lib/api';

	export let jobDescription: string;
	export let cvText: string;

	let matches: RequirementMatch[] = [];
	let isLoading = false;
	let hasFailed = false;

	$: hasMissing = matches.some((match) => !match.evidence);

	async function compare() {
		isLoading = true;
		hasFailed = false;
		try {
			matches = (await matchJob({ job_description: jobDescription, context_text: cvText })).matches;
		} catch {
			hasFailed = true;
		} finally {
			isLoading = false;
		}
	}
</script>

<section class="mb-8 p-6 bg-white border border-[#E2E8F0] rounded-xl shadow-sm">
	<div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
		<div>
			<h3 class="text-base font-bold text-[#0F172A]">
				{$_('match.title', { default: 'How your experience fits the job' })}
			</h3>
			{#if matches.length === 0}
				<p class="text-sm text-[#64748B] mt-1">
					{$_('match.intro', { default: 'Compare the main requirements with your CV.' })}
				</p>
			{/if}
		</div>
		{#if matches.length === 0}
			<button
				on:click={compare}
				disabled={isLoading}
				class="btn btn-secondary text-sm py-2 px-5 shrink-0"
			>
				{isLoading
					? $_('match.loading', { default: 'Comparing...' })
					: $_('match.start', { default: 'Compare' })}
			</button>
		{/if}
	</div>

	{#if hasFailed}
		<p role="alert" class="mt-4 text-sm text-[#92400E]">
			{$_('match.failed', {
				default: 'The comparison is not available right now. Your letter is not affected.'
			})}
		</p>
	{/if}

	{#if matches.length > 0}
		<ul class="mt-4 space-y-4">
			{#each matches as match}
				<li class="text-sm">
					<p class="font-semibold text-[#0F172A]">{match.requirement}</p>
					{#if match.evidence}
						<p class="mt-1 pl-3 border-l-2 border-emerald-400 text-[#334155]">
							<span class="font-semibold text-emerald-700">
								{$_('match.found', { default: 'From your CV:' })}
							</span>
							{match.evidence}
						</p>
					{:else}
						<p class="mt-1 pl-3 border-l-2 border-[#CBD5E1] text-[#64748B]">
							{$_('match.missing', { default: 'Not found in your CV' })}
						</p>
					{/if}
				</li>
			{/each}
		</ul>
		{#if hasMissing}
			<p class="mt-4 text-xs text-[#64748B]">
				{$_('match.hint', {
					default:
						'If you have this experience, add it to your CV or to the custom guidance and write the letter again.'
				})}
			</p>
		{/if}
	{/if}
</section>
