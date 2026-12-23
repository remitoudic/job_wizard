<script lang="ts">
	import { onMount, tick } from 'svelte';
	import { fade } from 'svelte/transition';
	import { _, locale } from 'svelte-i18n';
	import { step } from '../stores/wizard';
	import {
		parseJobUrl,
		generateCoverLetter,
		uploadImage,
		generatePdf,
		uploadContext,
		getAlternativeCoverLetter,
		saveApplication,
		checkDuplicateApplication,
		getUserCVs,
		rewriteLetter,
		type RewriteAction,
		API_URL
	} from '$lib/api';
	import { auth } from '../stores/auth';
	import SEO from '$lib/components/SEO.svelte';
	import JobMatch from '$lib/components/JobMatch.svelte';
	import ContextPreview from '$lib/components/ContextPreview.svelte';
	import { generateCoverLetterFilename } from '$lib/pdfUtils';
	import { watchJob, type ConnectionState } from '$lib/jobEvents';
	import { clearDraft, loadDraft, saveDraft } from '$lib/draft';
	import {
		applyRewrite,
		editVersion,
		personalise,
		undoRewrite,
		type LetterVersion
	} from '$lib/letterVersions';
	let jobUrl = '';
	let userName = '';
	let duplicateCheckResult: any = null;
	let showDuplicateWarning = false;
	let isCheckingDuplicate = false;

	$: if (jobUrl) {
		duplicateCheckResult = null;
		showDuplicateWarning = false;
	}

	function formatDate(isoString: string): string {
		if (!isoString) return '';
		const date = new Date(isoString);
		return date.toLocaleDateString($locale || 'en', {
			year: 'numeric',
			month: 'short',
			day: 'numeric'
		});
	}

	function handleProceedDuplicate() {
		showDuplicateWarning = false;
		duplicateCheckResult = null;
		step.set(2);
	}

	function handleCancelDuplicate() {
		showDuplicateWarning = false;
		duplicateCheckResult = null;
		jobUrl = '';
	}
	let imageFile: File | null = null;
	let imagePreview = '';
	let uploadedImageFilename = '';
	let contextText = '';
	let contextFilename = '';
	let customInstructions = '';

	// Settings
	let showSettings = false;
	// Single unified format selector: drives both template (PDF format) and language (AI writing)
	let selectedFormat: string = 'british';
	$: templateName = selectedFormat; // maps 1-to-1 to backend template_name
	$: language =
		selectedFormat === 'french'
			? 'french'
			: selectedFormat === 'german'
				? 'german'
				: selectedFormat === 'spanish'
					? 'spanish'
					: 'english';

	function handleLanguageSelect(e: Event) {
		handleLanguageChange((e.target as HTMLSelectElement).value);
	}

	function handleLanguageChange(newLang: string) {
		if (newLang === 'french') selectedFormat = 'french';
		else if (newLang === 'german') selectedFormat = 'german';
		else if (newLang === 'spanish') selectedFormat = 'spanish';
		else selectedFormat = 'british';
	}

	// Auto-detect language from job URL
	$: if (jobUrl) {
		try {
			// Ensure it has a protocol for robust URL parsing
			const urlStr = jobUrl.startsWith('http') ? jobUrl : `https://${jobUrl}`;
			const urlObj = new URL(urlStr);
			const hostname = urlObj.hostname.toLowerCase();
			const search = urlObj.search.toLowerCase();

			if (
				hostname.endsWith('.de') ||
				search.includes('language=de') ||
				search.includes('lang=de') ||
				search.includes('hl=de')
			) {
				selectedFormat = 'german';
			} else if (
				hostname.endsWith('.fr') ||
				search.includes('language=fr') ||
				search.includes('lang=fr') ||
				search.includes('hl=fr')
			) {
				selectedFormat = 'french';
			} else {
				// Fallback to simple string matching
				const lowerUrl = jobUrl.toLowerCase();
				if (lowerUrl.includes('.de/') || lowerUrl.endsWith('.de') || lowerUrl.includes('.de?')) {
					selectedFormat = 'german';
				} else if (
					lowerUrl.includes('.fr/') ||
					lowerUrl.endsWith('.fr') ||
					lowerUrl.includes('.fr?')
				) {
					selectedFormat = 'french';
				}
			}
		} catch (e) {
			// Fallback if URL parsing fails
			const lowerUrl = jobUrl.toLowerCase();
			if (lowerUrl.includes('.de/') || lowerUrl.endsWith('.de') || lowerUrl.includes('.de?')) {
				selectedFormat = 'german';
			} else if (
				lowerUrl.includes('.fr/') ||
				lowerUrl.endsWith('.fr') ||
				lowerUrl.includes('.fr?')
			) {
				selectedFormat = 'french';
			}
		}
	}

	// Contact Info
	let email = '';
	let phone = '';
	let linkedin = '';
	let website = '';
	let address = '';
	let addressStreet = '';
	let addressPostcode = '';
	let addressCity = '';
	let addressCountry = '';
	let firstName = '';
	let surname = '';

	let jobData: any = null;
	let coverLetter = '';
	let originalCoverLetter = ''; // Store original to allow re-replacing name
	let pdfUrl = '';
	let downloaded = false;

	let isParsing = false;
	let isGenerating = false;
	let generationProgress: Array<{ status: string; message: string; timestamp: number }> = [];
	let isPdfGenerating = false;
	let error = '';

	// Manual Input
	let isManualInput = false;
	let manualTitle = '';
	let manualCompany = '';
	let manualDescription = '';

	// Versions from different models
	let alternativeId = '';
	let source = '';
	let currentJobId = '';
	let connection: ConnectionState = 'connected';
	let stopWatching = () => {};

	// Edit Mode - Body
	let isEditing = false;
	let versionBeforeEdit: LetterVersion | undefined;

	// Edit Mode - Header
	let isEditingName = false;
	let isEditingDate = false;
	let isEditingSubject = false;

	let editableName = '';
	let editableDate = '';
	let editableSubject = '';
	let editableJobTitle = '';
	let editableCompany = '';
	let editableJobDescription = '';
	let lastGeneratedJobDescription = '';

	$: isJobDescEdited = Boolean(
		coverLetter &&
		editableJobDescription &&
		lastGeneratedJobDescription &&
		editableJobDescription.trim() !== lastGeneratedJobDescription.trim()
	);

	let isDateManuallyEdited = false;
	let isSubjectManuallyEdited = false;
	let hasAutoFilled = false;

	// User CVs for context
	let userCVs: any[] = [];
	let activeCV: any = null;
	let isLoadingCVs = false;

	async function fetchUserCVs() {
		if (!$auth.isAuthenticated) return;
		try {
			isLoadingCVs = true;
			const cvs = await getUserCVs();
			userCVs = cvs;
			activeCV = cvs.find((cv) => cv.is_active) || null;

			// If we have an active CV, and contextText is currently empty,
			// use the CV data as the context for LLM
			if (activeCV && !contextText) {
				// Use the parsed JSON data or raw content
				contextText = activeCV.cv_data || '';
			}
		} catch (err) {
			console.error('Failed to fetch user CVs:', err);
		} finally {
			isLoadingCVs = false;
		}
	}

	// Fetch CVs when user loggs in
	$: if ($auth.isAuthenticated) {
		fetchUserCVs();
	}

	// Sync contextText when activeCV changes (if not manually overridden by a file upload)
	$: if (activeCV && !contextFilename && !imageFile) {
		contextText = activeCV.cv_data || '';
	}

	// Update defaults when format changes
	$: if (selectedFormat && (jobData || isManualInput)) {
		const currentTitle = editableJobTitle || (jobData ? jobData.title : manualTitle);
		const currentCompany = editableCompany || (jobData ? jobData.company : manualCompany);

		if (selectedFormat === 'german') {
			if (!isDateManuallyEdited) {
				const now = new Date();
				const deMonths = [
					'Januar',
					'Februar',
					'März',
					'April',
					'Mai',
					'Juni',
					'Juli',
					'August',
					'September',
					'Oktober',
					'November',
					'Dezember'
				];
				editableDate = `${now.getDate()}. ${deMonths[now.getMonth()]} ${now.getFullYear()}`;
			}
			if (!isSubjectManuallyEdited) {
				editableSubject = `Bewerbung als ${currentTitle}`;
			}
		} else if (selectedFormat === 'french') {
			if (!isDateManuallyEdited) {
				const now = new Date();
				const frMonths = [
					'janvier',
					'février',
					'mars',
					'avril',
					'mai',
					'juin',
					'juillet',
					'août',
					'septembre',
					'octobre',
					'novembre',
					'décembre'
				];
				const cityPrefix = addressCity ? `À ${addressCity}, le ` : 'Le ';
				editableDate = `${cityPrefix}${now.getDate()} ${
					frMonths[now.getMonth()]
				} ${now.getFullYear()}`;
			}
			if (!isSubjectManuallyEdited) {
				editableSubject = `Objet : Candidature au poste de ${currentTitle}`;
			}
		} else if (selectedFormat === 'spanish') {
			if (!isDateManuallyEdited) {
				const now = new Date();
				const esMonths = [
					'enero',
					'febrero',
					'marzo',
					'abril',
					'mayo',
					'junio',
					'julio',
					'agosto',
					'septiembre',
					'octubre',
					'noviembre',
					'diciembre'
				];
				const cityPart = addressCity || 'Madrid'; // Fallback to Madrid
				editableDate = `${cityPart}, ${now.getDate()} de ${
					esMonths[now.getMonth()]
				} de ${now.getFullYear()}`;
			}
			if (!isSubjectManuallyEdited) {
				editableSubject = `Asunto: Candidatura para el puesto de ${currentTitle}`;
			}
		} else {
			if (!isDateManuallyEdited) {
				editableDate = new Date().toLocaleDateString('en-GB', {
					year: 'numeric',
					month: 'long',
					day: 'numeric'
				});
			}
			if (!isSubjectManuallyEdited) {
				editableSubject = `Re: Application for ${currentTitle} at ${currentCompany}`;
			}
		}
	}

	// Multiple cover letter versions
	let allCoverLetters: LetterVersion[] = [];
	let currentVersionIndex = 0;
	// Claims the backend could not find in the job or CV and that are still in the text
	$: unverifiedFacts = (allCoverLetters[currentVersionIndex]?.unverifiedFacts || []).filter(
		(fact) => coverLetter.includes(fact)
	);
	// New versions are added at the end, so names never change
	$: versionNames = allCoverLetters.map((_version, index) =>
		index === 0
			? $_('main.best_match', { default: 'Best match' })
			: `${$_('main.version', { default: 'Version' })} ${index + 1}`
	);
	let isLoadingAlternatives = false;

	// Put the current name into every version and refresh the visible letter
	function updateNameInCoverLetter() {
		const fullName = `${firstName} ${surname}`.trim();
		if (fullName) editableName = fullName;
		allCoverLetters = allCoverLetters.map((version) => personalise(version, fullName));
		showCurrentVersion();
	}

	function showCurrentVersion() {
		const version = allCoverLetters[currentVersionIndex];
		if (!version) return;
		if (version.text !== coverLetter) invalidatePdf();
		coverLetter = version.text;
		source = version.source;
	}

	// --- Draft: survives a refresh, but not a logout or "Start Over" ---
	const ANONYMOUS = 'anonymous';
	let isMounted = false;
	let draftOwner = '';
	let availableDraft: any = null;

	$: if (isMounted) setDraftOwner($auth.user ? `user-${$auth.user.id}` : ANONYMOUS);

	function setDraftOwner(owner: string) {
		if (owner === draftOwner) return;
		const isLogout = owner === ANONYMOUS && draftOwner !== '';
		draftOwner = owner;
		if (isLogout) {
			// The letter belongs to the account that has just logged out
			reset();
			hasAutoFilled = false;
		} else if (!jobData) {
			availableDraft = loadDraft(owner);
		}
	}

	// The CV text and photo are left out on purpose, so less personal data is stored
	$: currentDraft = {
		jobUrl,
		jobData,
		isManualInput,
		manualTitle,
		manualCompany,
		manualDescription,
		customInstructions,
		userName,
		firstName,
		surname,
		email,
		phone,
		linkedin,
		website,
		address,
		addressStreet,
		addressPostcode,
		addressCity,
		addressCountry,
		coverLetter,
		originalCoverLetter,
		allCoverLetters,
		currentVersionIndex,
		editableName,
		editableDate,
		editableSubject,
		editableJobTitle,
		editableCompany,
		editableJobDescription,
		lastGeneratedJobDescription,
		isDateManuallyEdited,
		isSubjectManuallyEdited,
		selectedFormat
	};

	// Without the fields that change when other versions arrive in the background,
	// because those do not change the letter the user downloaded
	$: letterState = JSON.stringify({
		...currentDraft,
		allCoverLetters: undefined,
		currentVersionIndex: undefined,
		lastGeneratedJobDescription: undefined
	});
	let pdfState = ''; // The letter in the PDF. Empty if it could not be saved to the history
	let finishedState = ''; // The letter that was downloaded. Any later change makes it unfinished

	$: if (draftOwner && jobData) {
		availableDraft = null;
		if (letterState === finishedState) clearDraft();
		else saveDraft(draftOwner, currentDraft);
	}

	async function restoreDraft() {
		const draft = availableDraft;
		availableDraft = null;
		jobUrl = draft.jobUrl;
		// Let the language detection for the URL run before the saved language is set
		await tick();
		({
			jobUrl,
			jobData,
			isManualInput,
			manualTitle,
			manualCompany,
			manualDescription,
			customInstructions,
			userName,
			firstName,
			surname,
			email,
			phone,
			linkedin,
			website,
			address,
			addressStreet,
			addressPostcode,
			addressCity,
			addressCountry,
			coverLetter,
			originalCoverLetter,
			allCoverLetters,
			currentVersionIndex,
			editableName,
			editableDate,
			editableSubject,
			editableJobTitle,
			editableCompany,
			editableJobDescription,
			lastGeneratedJobDescription,
			isDateManuallyEdited,
			isSubjectManuallyEdited,
			selectedFormat
		} = draft);
		source = allCoverLetters[currentVersionIndex]?.source || '';
		step.set(coverLetter ? 3 : 2);
	}

	function discardDraft() {
		availableDraft = null;
		clearDraft();
	}

	function startOver() {
		if (
			coverLetter &&
			!confirm(
				$_('main.confirm_start_over', {
					default: 'Start over? Your letter and all changes will be deleted.'
				})
			)
		) {
			return;
		}
		reset();
	}

	async function handleParseJob(advance = true) {
		jobUrl = jobUrl.trim();
		if (!jobUrl) {
			error = $_('main.error_url', { default: 'Please enter a job URL' });
			return;
		}

		isParsing = true;
		error = '';
		isManualInput = false;
		showDuplicateWarning = false;
		duplicateCheckResult = null;

		try {
			// Step 1: Parse the job URL first to resolve redirects/canonical URLs
			jobData = await parseJobUrl(jobUrl);
			editableJobTitle = jobData?.title || '';
			editableCompany = jobData?.company || '';
			editableJobDescription = jobData?.full_description || jobData?.description || '';
			lastGeneratedJobDescription = '';
			clearLetter();

			// Step 2: Check for duplicates using the resolved canonical URL
			if ($auth.isAuthenticated && jobData?.url) {
				isCheckingDuplicate = true;
				try {
					const result = await checkDuplicateApplication(jobData.url);
					if (result.is_duplicate) {
						duplicateCheckResult = result;
						showDuplicateWarning = true;
						return; // Svelte's finally will run and set isParsing = false, keeping warning active
					}
				} catch (e: any) {
					console.warn('Failed to check duplicate application:', e);
				} finally {
					isCheckingDuplicate = false;
				}
			}

			if (advance) {
				step.set(2);
			}
		} catch (e: any) {
			error = e.message || $_('main.error_parse', { default: 'Failed to parse job URL' });
		} finally {
			isParsing = false;
		}
	}

	async function handleFileUpload(event: Event) {
		const target = event.target as HTMLInputElement;
		const file = target.files?.[0];

		if (file) {
			error = '';

			// Check if image or PDF
			if (file.type.startsWith('image/')) {
				imageFile = file;
				imagePreview = URL.createObjectURL(file);
				contextFilename = ''; // Clear context if switching to image

				try {
					const result = await uploadImage(file);
					uploadedImageFilename = result.filename;
				} catch (e: any) {
					error = $_('main.error_image', { default: 'Failed to upload image' });
				}
			} else if (file.type === 'application/pdf') {
				// Handle PDF context
				imageFile = null;
				imagePreview = '';
				uploadedImageFilename = '';

				try {
					const result = await uploadContext(file);
					contextText = result.text;
					contextFilename = result.filename;
				} catch (e: any) {
					error = $_('main.error_pdf_upload', {
						default: 'Failed to upload and parse PDF context'
					});
				}
			} else {
				error = $_('main.error_file_type', { default: 'Please upload an image or PDF file' });
			}
		}
	}

	async function handleGenerateCoverLetter() {
		if (!jobData) return;

		if (editableJobDescription) {
			jobData.description = editableJobDescription;
			jobData.full_description = editableJobDescription;
		}
		jobData.title = editableJobTitle || jobData.title;
		jobData.company = editableCompany || jobData.company;

		isEditing = false;
		isGenerating = true;
		error = '';
		generationProgress = [];
		allCoverLetters = [];
		currentVersionIndex = 0;

		try {
			const { job_id } = await generateCoverLetter({
				job_description: jobData,
				user_name: userName || 'Applicant',
				context_text: contextText,
				custom_instructions: customInstructions,
				language
			});

			if (!job_id) throw new Error('No job ID received from server');

			currentJobId = job_id;
			listenToJob();

			// Initialize Editable Header Fields if not already edited
			if (!editableJobTitle) editableJobTitle = jobData?.title || '';
			if (!editableCompany) editableCompany = jobData?.company || '';
			editableName = firstName || surname ? `${firstName} ${surname}`.trim() : userName || '';
		} catch (e: any) {
			error = e.message || $_('main.error_generation', { default: 'Failed to start generation' });
			isGenerating = false;
			isLoadingAlternatives = false;
		}
	}

	function listenToJob() {
		stopListening();
		stopWatching = watchJob(`${API_URL}/api/events/${currentJobId}`, handleJobEvent, (state) => {
			connection = state;
			if (state === 'lost') {
				isGenerating = false;
				isLoadingAlternatives = false;
			}
		});
	}

	function stopListening() {
		stopWatching();
		stopWatching = () => {};
		connection = 'connected';
	}

	// Continue with the same job, so no second letter is written without need
	function retryConnection() {
		if (allCoverLetters.length > 0) isLoadingAlternatives = true;
		else isGenerating = true;
		listenToJob();
	}

	function handleJobEvent(data: any) {
		let msg = data.message;
		if (!msg) {
			if (data.status === 'alternative_ready') {
				msg = `Alternative draft completed by ${data.source}`;
			} else if (data.status === 'error') {
				msg = `An error occurred.`;
			} else {
				msg = `Processing: ${data.status}`;
			}
		}

		// Add to progression list
		const progressStatus = data.step || data.status;
		// The latest status is sent again after a reconnect
		if (generationProgress.at(-1)?.status !== progressStatus || progressStatus.endsWith('ready')) {
			generationProgress = [
				...generationProgress,
				{ status: progressStatus, message: msg, timestamp: Date.now() }
			];
		}

		// Handle Step: Extraction Done
		if (data.status === 'extracted' && data.contact_info) {
			const info = data.contact_info;
			if (info.first_name) firstName = info.first_name;
			if (info.surname) surname = info.surname;
			if (info.email) email = info.email;
			if (info.phone) phone = info.phone;
			if (info.linkedin) linkedin = info.linkedin;
			if (info.website) website = info.website;
			if (info.address) address = info.address;
			if (info.address_street) addressStreet = info.address_street;
			if (info.address_postcode) addressPostcode = info.address_postcode;
			if (info.address_city) addressCity = info.address_city;
			if (info.address_country) addressCountry = info.address_country;

			if (info.name && !userName) {
				userName = info.name;
			}
		}

		// Primary letter: the backend already picked the best one. Add it before
		// any alternatives, so it always comes first. After a reconnect, the latest
		// event is sent again: later events carry the primary letter separately.
		const isFirstEvent = data.status === 'partial' || data.status === 'completed';
		const primary = data.primary || (isFirstEvent && data.text ? data : null);
		if (primary && allCoverLetters.length === 0) {
			allCoverLetters = [
				{
					text: primary.text,
					rawText: primary.text,
					unverifiedFacts: primary.unverified_facts,
					source: primary.source
				}
			];

			originalCoverLetter = primary.text;
			updateNameInCoverLetter();

			// Show the first letter, unless the user went back to change something
			if ($step === 2) {
				step.set(3);
			}

			if (primary.alternative_id) {
				alternativeId = primary.alternative_id;
			}
			if (data.status !== 'completed') {
				isLoadingAlternatives = true;
				setTimeout(() => loadAlternatives(), 2000);
			}
		}

		// If backend provided pre-finished alternatives, add them now
		if (data.alternatives && Array.isArray(data.alternatives)) {
			data.alternatives.forEach((alt: any) => {
				if (!allCoverLetters.some((l) => l.source === alt.source)) {
					if (alt.status === 'failed' || !alt.text || alt.text.startsWith('Generation failed')) {
						console.log(`Model generation failed for: ${alt.source}`, alt.text);
						return;
					}
					allCoverLetters = [
						...allCoverLetters,
						{
							text: alt.text,
							rawText: alt.text,
							unverifiedFacts: alt.unverified_facts,
							source: alt.source,
							status: alt.status || 'completed'
						}
					];
				}
			});
		}

		// Handle Step: Alternative Ready
		if (data.status === 'alternative_ready') {
			if (data.text && data.source && !allCoverLetters.some((l) => l.source === data.source)) {
				if (data.text.startsWith('Generation failed')) {
					console.log(`Model generation failed for: ${data.source}`, data.text);
				} else {
					allCoverLetters = [
						...allCoverLetters,
						{
							text: data.text,
							rawText: data.text,
							unverifiedFacts: data.unverified_facts,
							source: data.source,
							status: 'completed'
						}
					];
				}
			}

			// Always sync from data.alternatives if backend provides it
			if (data.alternatives && Array.isArray(data.alternatives)) {
				data.alternatives.forEach((alt: any) => {
					if (!allCoverLetters.some((l) => l.source === alt.source)) {
						if (alt.status === 'failed' || !alt.text || alt.text.startsWith('Generation failed')) {
							console.log(`Model generation failed for: ${alt.source}`, alt.text);
							return;
						}
						allCoverLetters = [
							...allCoverLetters,
							{
								text: alt.text,
								rawText: alt.text,
								unverifiedFacts: alt.unverified_facts,
								source: alt.source,
								status: alt.status || 'completed'
							}
						];
					}
				});
			}
		}

		// Handle Step: Completed
		if (data.status === 'completed') {
			if (data.text && data.source && !allCoverLetters.some((l) => l.source === data.source)) {
				// 'completed' was emitted when the final background alternative finished
				if (!data.text.startsWith('Generation failed')) {
					allCoverLetters = [
						...allCoverLetters,
						{
							text: data.text,
							rawText: data.text,
							unverifiedFacts: data.unverified_facts,
							source: data.source,
							status: 'completed'
						}
					];
				}
			}

			// If backend provided pre-finished alternatives, add them now
			if (data.alternatives && Array.isArray(data.alternatives)) {
				data.alternatives.forEach((alt: any) => {
					if (!allCoverLetters.some((l) => l.source === alt.source)) {
						if (alt.status === 'failed' || !alt.text || alt.text.startsWith('Generation failed')) {
							console.log(`Model generation failed for: ${alt.source}`, alt.text);
							return;
						}
						allCoverLetters = [
							...allCoverLetters,
							{
								text: alt.text,
								rawText: alt.text,
								unverifiedFacts: alt.unverified_facts,
								source: alt.source,
								status: alt.status || 'completed'
							}
						];
					}
				});
			}

			if (alternativeId) {
				loadAlternatives();
			}
			isGenerating = false;
			isLoadingAlternatives = false;
			lastGeneratedJobDescription =
				editableJobDescription || (jobData ? jobData.full_description || jobData.description : '');
			stopListening();
		}

		// Handle Error
		if (data.status === 'error') {
			error = data.message;
			isGenerating = false;
			isLoadingAlternatives = false;
			stopListening();
		}
	}

	async function loadAlternatives() {
		const requestedId = alternativeId;
		if (!requestedId) return;

		try {
			const altResult = await getAlternativeCoverLetter(requestedId);
			// The user has started over in the meantime
			if (requestedId !== alternativeId) return;

			if (altResult) {
				let newAlternatives = [];
				let isComplete = true;

				// Handle new format { status, alternatives }
				if (altResult.alternatives && Array.isArray(altResult.alternatives)) {
					newAlternatives = altResult.alternatives;
					isComplete = altResult.status === 'completed';
				}
				// Handle legacy array format (just in case)
				else if (Array.isArray(altResult)) {
					newAlternatives = altResult;
					isComplete = true; // Assume complete if legacy array
				}
				// Handle legacy single object
				else if (altResult.text) {
					newAlternatives = [altResult];
					isComplete = true;
				}

				const mapped: any[] = [...allCoverLetters];

				newAlternatives.forEach((alt: any) => {
					if (!mapped.some((m) => m.source === alt.source)) {
						if (alt.status === 'failed' || !alt.text || alt.text.startsWith('Generation failed')) {
							console.log(`Model generation failed for: ${alt.source}`, alt.text);
							return;
						}
						mapped.push({
							text: alt.text,
							rawText: alt.text,
							unverifiedFacts: alt.unverified_facts,
							source: alt.source,
							status: alt.status || 'completed'
						});
					}
				});

				// Update list
				allCoverLetters = mapped;

				updateNameInCoverLetter();

				if (!isComplete) {
					// Poll again
					setTimeout(() => loadAlternatives(), 2000);
				} else {
					isLoadingAlternatives = false;
					isGenerating = false;
					stopListening();
				}
			}
		} catch (e) {
			console.log('Error loading alternatives or not ready:', e);
			if (isLoadingAlternatives || isGenerating) {
				setTimeout(() => loadAlternatives(), 3000);
			}
		}
	}

	function switchVersion(index: number) {
		if (!allCoverLetters[index]) return;
		if (isEditing) closeEditor();
		currentVersionIndex = index;
		updateNameInCoverLetter();
	}

	function handleManualSubmit() {
		if (!manualTitle || !manualCompany || !manualDescription) {
			error = $_('main.error_fields', { default: 'Please fill in all manual fields' });
			return;
		}
		error = '';
		// A letter for another job must not be shown for this one
		if (
			jobData?.title !== manualTitle ||
			jobData?.company !== manualCompany ||
			jobData?.description !== manualDescription
		) {
			clearLetter();
		}
		jobData = {
			title: manualTitle,
			company: manualCompany,
			description: manualDescription,
			requirements: [],
			url: jobUrl && jobUrl.startsWith('http') ? jobUrl : `manual-${Date.now()}`
		};
		editableJobTitle = manualTitle;
		editableCompany = manualCompany;
		editableJobDescription = manualDescription;
		lastGeneratedJobDescription = '';
		step.set(2);
	}

	async function handleGeneratePdf() {
		if (!coverLetter.trim() || !jobData) return;

		isEditing = false;
		isPdfGenerating = true;
		error = '';
		const requestedState = letterState;
		let isInHistory = true;

		try {
			// preparing header object
			const header = {
				name: userName,
				email,
				phone,
				linkedin,
				address,
				address_street: addressStreet,
				address_postcode: addressPostcode,
				address_city: addressCity,
				address_country: addressCountry
			};

			// Saving application to database
			// Saving application to database (only if logged in)
			if ($auth.isAuthenticated) {
				try {
					const finalJobUrl =
						jobData.url && (jobData.url.startsWith('http') || jobData.url.startsWith('manual-'))
							? jobData.url
							: jobUrl && jobUrl.startsWith('http')
								? jobUrl
								: `manual-${Date.now()}`;

					await saveApplication({
						job_url: finalJobUrl,
						job_title: editableJobTitle || jobData.title,
						job_company: editableCompany || jobData.company,
						job_description: jobData.full_description || jobData.description, // Use full description if available
						job_requirements: jobData.requirements || [],
						job_source: jobData.source || 'unknown',
						generated_letters:
							allCoverLetters.length > 0
								? allCoverLetters.map((l) => ({
										// Keep the original text, so edits can be compared with cover_letter_body
										model: l.source || 'unknown',
										letter: l.rawText,
										timestamp: new Date().toISOString() // API expects this
									}))
								: [
										{
											model: source || 'unknown',
											letter: originalCoverLetter || coverLetter,
											timestamp: new Date().toISOString()
										}
									],
						selected_letter_index: allCoverLetters.length > 0 ? currentVersionIndex : 0,
						header: header,
						cover_letter_body: coverLetter
					});
				} catch (err: any) {
					console.warn('Failed to save application to history:', err);
					isInHistory = false;
					// Surface error cleanly without blocking PDF generation
					error = `${$_('main.error_history', { default: 'The PDF is ready, but the application could not be saved to your history:' })} ${err.message || err}`;
				}
			}

			const result = await generatePdf({
				cover_letter: coverLetter,
				job_title: editableJobTitle || jobData.title,
				company: editableCompany || jobData.company,
				user_name: userName || 'Applicant',
				first_name: firstName,
				surname: surname,
				image_filename: uploadedImageFilename,
				email,
				phone,
				linkedin,
				template_name: templateName,
				custom_date: editableDate,
				custom_subject: editableSubject,
				full_name: editableName,
				address,
				address_street: addressStreet,
				address_postcode: addressPostcode,
				address_city: addressCity,
				address_country: addressCountry
			});

			pdfUrl = result.url;
			pdfState = isInHistory ? requestedState : '';

			// Auto-download
			handleDownload();
			// The user changed the letter in the meantime, so the next download needs a new PDF
			if (letterState !== requestedState) invalidatePdf();
		} catch (e: any) {
			error = e.message || $_('main.error_pdf', { default: 'Failed to generate PDF' });
		} finally {
			isPdfGenerating = false;
		}
	}

	async function handleDownload() {
		if (!pdfUrl) return;
		const requestedState = pdfState;

		// The backend now returns a URL like /api/download/{filename}
		// or /api/uploads/{filename}. We need to prepend API_URL if not already there.
		const fullUrl = pdfUrl.startsWith('http') ? pdfUrl : `${API_URL}${pdfUrl}`;

		try {
			// Prepare headers
			const headers: Record<string, string> = {};
			if ($auth.token) {
				headers['Authorization'] = `Bearer ${$auth.token}`;
			}

			// Fetch blob with credentials to include cookies if token is null
			const response = await fetch(fullUrl, {
				headers,
				credentials: 'include'
			});

			if (!response.ok) {
				throw new Error(`Server returned ${response.status}: ${response.statusText}`);
			}

			const blob = await response.blob();
			const blobUrl = window.URL.createObjectURL(blob);

			const link = document.createElement('a');
			link.href = blobUrl;
			const companyVal = editableCompany || (jobData ? jobData.company : '') || manualCompany;
			const company = companyVal ? companyVal.replace(/[^a-zA-Z0-9]/g, '_') : 'Company';
			const name =
				firstName || surname
					? `${firstName}_${surname}`.replace(/[^a-zA-Z0-9_]/g, '_')
					: (userName || 'Applicant').replace(/[^a-zA-Z0-9_]/g, '_');
			const date = new Date().toISOString().split('T')[0]; // YYYY-MM-DD

			link.download = generateCoverLetterFilename(language, name, company, date);
			document.body.appendChild(link);
			link.click();
			document.body.removeChild(link);

			// Cleanup
			window.URL.revokeObjectURL(blobUrl);

			finishedState = requestedState;

			// Update UI state
			setTimeout(() => {
				downloaded = !!pdfUrl;
			}, 1000);
		} catch (e) {
			console.error('Download failed:', e);
			// Fallback to direct link if fetch fails
			window.open(fullUrl, '_blank');
		}
	}

	function invalidatePdf() {
		if (pdfUrl) {
			pdfUrl = '';
			downloaded = false;
		}
	}

	function clearLetter() {
		stopListening();
		currentJobId = '';
		alternativeId = '';
		allCoverLetters = [];
		currentVersionIndex = 0;
		generationProgress = [];
		isGenerating = false;
		isLoadingAlternatives = false;
		coverLetter = '';
		originalCoverLetter = '';
		isEditing = false;
		rewriteError = '';
		source = '';
		pdfState = '';
		finishedState = '';
		invalidatePdf();
	}

	function reset() {
		clearDraft();
		clearLetter();
		website = '';
		address = '';
		addressStreet = '';
		addressPostcode = '';
		addressCity = '';
		addressCountry = '';
		jobUrl = '';
		userName = '';
		imageFile = null;
		imagePreview = '';
		uploadedImageFilename = '';
		contextText = '';
		contextFilename = '';
		customInstructions = '';
		firstName = '';
		surname = '';
		email = '';
		phone = '';
		linkedin = '';
		jobData = null;
		coverLetter = '';
		pdfUrl = '';
		downloaded = false;
		isParsing = false;
		isGenerating = false;
		isPdfGenerating = false;
		duplicateCheckResult = null;
		showDuplicateWarning = false;
		isCheckingDuplicate = false;
		error = '';
		step.set(1);

		// Reset format selection
		selectedFormat = 'british';
		isManualInput = false;
		manualTitle = '';
		manualCompany = '';
		manualDescription = '';

		// Reset Edit Modes
		isEditing = false;
		isEditingName = false;
		isEditingDate = false;
		isEditingSubject = false;
		editableName = '';
		editableDate = '';
		editableSubject = '';
		editableJobTitle = '';
		editableCompany = '';
		editableJobDescription = '';
		lastGeneratedJobDescription = '';
		isDateManuallyEdited = false;
		isSubjectManuallyEdited = false;
	}

	// --- Quick rewrites ---
	let rewriting: string | null = null; // The action, or the number of the paragraph
	let rewriteError = '';

	// Greeting, sign-off and name are short and stay as they are
	const isRewritable = (paragraph: string) => paragraph.trim().length >= 60;

	async function handleRewrite(action: RewriteAction, paragraphIndex?: number) {
		const index = currentVersionIndex;
		const text = coverLetter;
		rewriting = action === 'paragraph' ? `${paragraphIndex}` : action;
		rewriteError = '';
		try {
			const result = await rewriteLetter({
				text,
				action,
				paragraph_index: paragraphIndex,
				language,
				company: editableCompany || jobData?.company || ''
			});
			// Ignore the answer when the text has changed in the meantime
			if (allCoverLetters[index]?.text !== text) return;
			allCoverLetters[index] = applyRewrite(
				allCoverLetters[index],
				result.text,
				result.unverified_facts
			);
			updateNameInCoverLetter();
		} catch (e) {
			rewriteError = $_('main.rewrite_failed', {
				default: 'The text could not be rewritten. Your letter is unchanged.'
			});
		} finally {
			rewriting = null;
		}
	}

	$: rewriteActions = [
		['shorter', $_('main.shorter', { default: 'Shorter' })],
		['more_formal', $_('main.more_formal', { default: 'More formal' })]
	] as [RewriteAction, string][];

	function handleUndoRewrite() {
		allCoverLetters[currentVersionIndex] = undoRewrite(allCoverLetters[currentVersionIndex]);
		rewriteError = '';
		updateNameInCoverLetter();
	}

	function startEditing() {
		versionBeforeEdit = allCoverLetters[currentVersionIndex];
		isEditing = true;
	}

	// Saves while the user types, so the PDF, the history and the draft always have the same text
	function editLetter(text: string) {
		coverLetter = text;
		// Update the version in the list too, so switching doesn't lose the edit
		if (allCoverLetters[currentVersionIndex]) {
			allCoverLetters[currentVersionIndex] = editVersion(
				allCoverLetters[currentVersionIndex],
				text
			);
		}
		invalidatePdf();
	}

	function undoEdit() {
		if (!versionBeforeEdit) return;
		allCoverLetters[currentVersionIndex] = versionBeforeEdit;
		updateNameInCoverLetter();
	}

	function closeEditor() {
		// An empty letter cannot be shown or downloaded
		if (!coverLetter.trim()) undoEdit();
		isEditing = false;
	}

	function toggleSettings() {
		showSettings = !showSettings;
	}

	// Pre-fill contact fields from logged-in user profile once available
	$: if ($auth.user && !hasAutoFilled) {
		const user = $auth.user;
		if (user.first_name) firstName = user.first_name;
		if (user.surname) surname = user.surname;
		if (user.email) email = user.email;
		if (user.phone) phone = user.phone;
		if (user.linkedin_url) linkedin = user.linkedin_url;
		if (user.website_url) website = user.website_url;
		if (user.street) addressStreet = user.street;
		if (user.postcode) addressPostcode = user.postcode;
		if (user.city) addressCity = user.city;
		if (user.country) addressCountry = user.country;

		const fullName = `${user.first_name || ''} ${user.surname || ''}`.trim();
		if (fullName) {
			userName = fullName;
			editableName = fullName;
		}
		hasAutoFilled = true;
	}

	// Close settings when clicking outside
	onMount(() => {
		const handleClickOutside = (event: MouseEvent) => {
			const settingsMenu = document.getElementById('settings-menu');
			const settingsBtn = document.getElementById('settings-btn');
			if (
				showSettings &&
				settingsMenu &&
				settingsBtn &&
				!settingsMenu.contains(event.target as Node) &&
				!settingsBtn.contains(event.target as Node)
			) {
				showSettings = false;
			}
		};
		document.addEventListener('click', handleClickOutside);
		isMounted = true;
		return () => {
			document.removeEventListener('click', handleClickOutside);
			stopListening();
		};
	});
</script>

<SEO
	title="Vite a Job - AI Cover Letter Generator"
	description="Learn how to write a cover letter that beats the ATS. Our AI-powered generator creates professional, personalized applications in seconds to help you get more interviews."
/>

<div class="min-h-screen py-16 px-4">
	<div class="max-w-3xl mx-auto">
		<div class="text-center mb-16 px-4">
			<h1 class="text-5xl font-extrabold text-[#0F172A] tracking-tight mb-4">Vite a Job</h1>
			<p class="text-lg text-[#334155] max-w-lg mx-auto leading-relaxed">
				{$_('main.hero_subtitle', {
					default:
						'Craft professional, personalized cover letters in seconds. Just paste a LinkedIn job URL and let AI do the heavy lifting.'
				})}
			</p>
		</div>

		<!-- Progress Steps -->
		<div class="flex justify-center mb-16">
			<div class="flex items-center w-full max-w-md">
				<div class="flex flex-col items-center flex-1 relative">
					<button
						class="w-10 h-10 rounded-full flex items-center justify-center font-bold transition-all {$step >=
						1
							? 'bg-[#0369A1] text-white shadow-sm'
							: 'bg-[#E2E8F0] text-[#64748B]'} cursor-pointer hover:bg-[#0284C7]"
						on:click={() => step.set(1)}
					>
						1
					</button>
					<span
						class="mt-2 text-xs font-semibold uppercase tracking-wider {$step >= 1
							? 'text-[#0369A1]'
							: 'text-[#64748B]'}">{$_('main.step_details', { default: 'Details' })}</span
					>
				</div>
				<div class="w-20 h-0.5 {$step >= 2 ? 'bg-[#0369A1]' : 'bg-[#E2E8F0]'} -mt-6"></div>
				<div class="flex flex-col items-center flex-1 relative">
					<button
						class="w-10 h-10 rounded-full flex items-center justify-center font-bold transition-all {$step >=
						2
							? 'bg-[#0369A1] text-white shadow-sm'
							: 'bg-[#E2E8F0] text-[#64748B]'} {jobData
							? 'cursor-pointer hover:bg-[#0284C7]'
							: 'cursor-default'}"
						on:click={() => {
							if (jobData) step.set(2);
						}}
					>
						2
					</button>
					<span
						class="mt-2 text-xs font-semibold uppercase tracking-wider {$step >= 2
							? 'text-[#0369A1]'
							: 'text-[#64748B]'}">{$_('main.step_review', { default: 'Review' })}</span
					>
				</div>
				<div class="w-20 h-0.5 {$step >= 3 ? 'bg-[#0369A1]' : 'bg-[#E2E8F0]'} -mt-6"></div>
				<div class="flex flex-col items-center flex-1 relative">
					<button
						class="w-10 h-10 rounded-full flex items-center justify-center font-bold transition-all {$step >=
						3
							? 'bg-[#0369A1] text-white shadow-sm'
							: 'bg-[#E2E8F0] text-[#64748B]'} {coverLetter
							? 'cursor-pointer hover:bg-[#0284C7]'
							: 'cursor-default'}"
						on:click={() => {
							if (coverLetter) step.set(3);
						}}
					>
						3
					</button>
					<span
						class="mt-2 text-xs font-semibold uppercase tracking-wider {$step >= 3
							? 'text-[#0369A1]'
							: 'text-[#64748B]'}">{$_('main.step_result', { default: 'Result' })}</span
					>
				</div>
			</div>
		</div>

		<!-- Error Message -->
		{#if connection !== 'connected'}
			<div
				role={connection === 'lost' ? 'alert' : 'status'}
				class="mb-8 p-4 rounded-md border border-[#FCD34D] bg-[#FFFBEB] text-sm text-[#92400E] flex flex-col sm:flex-row sm:items-center justify-between gap-4"
			>
				{#if connection === 'lost'}
					<span>
						{$_('main.connection_lost', {
							default: 'Connection lost. Your letter may still be finished in the meantime.'
						})}
					</span>
					<button on:click={retryConnection} class="btn btn-primary text-sm py-2 px-5 shrink-0">
						{$_('main.retry', { default: 'Retry' })}
					</button>
				{:else}
					{$_('main.reconnecting', { default: 'Connection interrupted. Reconnecting...' })}
				{/if}
			</div>
		{/if}

		{#if availableDraft}
			<div
				role="status"
				class="mb-8 p-4 rounded-md border border-sky-200 bg-sky-50 text-sm text-[#0F172A] flex flex-col sm:flex-row sm:items-center justify-between gap-4"
			>
				<span>
					{$_('main.draft_found', { default: 'You have an unfinished letter:' })}
					<strong>
						{[
							availableDraft.editableJobTitle || availableDraft.jobData?.title,
							availableDraft.editableCompany || availableDraft.jobData?.company
						]
							.filter(Boolean)
							.join(', ')}
					</strong>
				</span>
				<span class="flex gap-4 shrink-0">
					<button on:click={discardDraft} class="font-semibold text-[#64748B] hover:text-[#0F172A]">
						{$_('main.draft_discard', { default: 'Delete draft' })}
					</button>
					<button on:click={restoreDraft} class="btn btn-primary text-sm py-2 px-5">
						{$_('main.draft_restore', { default: 'Continue' })}
					</button>
				</span>
			</div>
		{/if}

		{#if error}
			<div
				class="mb-8 p-4 bg-red-50 border border-red-100 text-red-700 rounded-md text-sm flex flex-col gap-4"
			>
				<div class="flex items-start gap-3">
					<svg
						xmlns="http://www.w3.org/2000/svg"
						class="h-5 w-5 text-red-500 shrink-0"
						fill="none"
						viewBox="0 0 24 24"
						stroke="currentColor"
					>
						<path
							stroke-linecap="round"
							stroke-linejoin="round"
							stroke-width="2"
							d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"
						/>
					</svg>
					<span class="flex-1">{error}</span>
				</div>

				{#if error}
					<div class="pl-8">
						<button
							on:click={() => {
								isManualInput = true;
								error = '';
							}}
							class="text-[#0369A1] font-semibold hover:underline flex items-center gap-1.5 transition-all"
						>
							<svg
								xmlns="http://www.w3.org/2000/svg"
								class="h-4 w-4"
								fill="none"
								viewBox="0 0 24 24"
								stroke="currentColor"
							>
								<path
									stroke-linecap="round"
									stroke-linejoin="round"
									stroke-width="2"
									d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"
								/>
							</svg>
							{$_('main.enter_details', {
								default: $_('main.enter_details', { default: 'Enter details manually' })
							})}
						</button>
					</div>
				{/if}
			</div>
		{/if}

		<!-- Step 1: Input -->
		{#if $step === 1}
			<div class="card">
				<div class="mb-8">
					<h2 class="text-2xl font-bold text-[#0F172A] mb-2">
						{$_('main.get_started', { default: 'Get Started' })}
					</h2>
					<div class="flex items-center justify-between">
						<p class="text-[#334155] text-sm">
							{#if isManualInput}
								{$_('main.enter_details_manually', {
									default: 'Enter the job details manually below.'
								})}
							{:else}
								{$_('main.paste_link_below', {
									default: 'Paste the link to the job posting below.'
								})}
							{/if}
						</p>
						{#if !isManualInput}
							<button
								id="manual-entry-shortcut"
								on:click={() => {
									isManualInput = true;
									error = '';
								}}
								class="text-[#94A3B8] hover:text-[#0369A1] text-xs flex items-center gap-1 transition-colors duration-200"
							>
								<svg
									xmlns="http://www.w3.org/2000/svg"
									class="h-3 w-3"
									fill="none"
									viewBox="0 0 24 24"
									stroke="currentColor"
								>
									<path
										stroke-linecap="round"
										stroke-linejoin="round"
										stroke-width="2"
										d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"
									/>
								</svg>
								{$_('main.enter_manually', { default: 'Enter manually' })}
							</button>
						{:else}
							<button
								id="url-entry-shortcut"
								on:click={() => {
									isManualInput = false;
									error = '';
								}}
								class="text-[#94A3B8] hover:text-[#0369A1] text-xs flex items-center gap-1 transition-colors duration-200"
							>
								<svg
									xmlns="http://www.w3.org/2000/svg"
									class="h-3 w-3"
									fill="none"
									viewBox="0 0 24 24"
									stroke="currentColor"
								>
									<path
										stroke-linecap="round"
										stroke-linejoin="round"
										stroke-width="2"
										d="M13.828 10.172a4 4 0 00-5.656 0l-4 4a4 4 0 105.656 5.656l1.102-1.101m-.758-4.899a4 4 0 005.656 0l4-4a4 4 0 00-5.656-5.656l-1.1 1.1"
									/>
								</svg>
								{$_('main.use_job_url', { default: 'Use job URL' })}
							</button>
						{/if}
					</div>
				</div>

				<div class="space-y-8">
					{#if isManualInput}
						<div class="grid grid-cols-1 md:grid-cols-2 gap-4">
							<div>
								<label
									for="manual-title"
									class="block text-xs font-bold uppercase tracking-wider text-[#64748B] mb-2"
									>{$_('main.job_title', {
										default: $_('main.job_title', { default: 'Job Title' })
									})}</label
								>
								<input
									id="manual-title"
									type="text"
									bind:value={manualTitle}
									class="input text-sm"
									placeholder={$_('main.job_title_example', {
										default: $_('main.job_title_example', {
											default: 'e.g. Senior Software Engineer'
										})
									})}
								/>
							</div>
							<div>
								<label
									for="manual-company"
									class="block text-xs font-bold uppercase tracking-wider text-[#64748B] mb-2"
									>{$_('main.company_name', {
										default: $_('main.company_name', { default: 'Company Name' })
									})}</label
								>
								<input
									id="manual-company"
									type="text"
									bind:value={manualCompany}
									class="input text-sm"
									placeholder={$_('main.company_example', {
										default: $_('main.company_example', { default: 'e.g. Acme Corp' })
									})}
								/>
							</div>
						</div>
						<div>
							<label
								for="manual-desc"
								class="block text-xs font-bold uppercase tracking-wider text-[#64748B] mb-2"
								>{$_('main.job_description', { default: 'Job Description' })}</label
							>
							<textarea
								id="manual-desc"
								bind:value={manualDescription}
								rows="8"
								class="input text-sm resize-none"
								placeholder={$_('main.job_description_hint', {
									default: $_('main.job_description_hint', {
										default: 'Paste the full job description here...'
									})
								})}
							></textarea>
						</div>
					{:else if showDuplicateWarning && duplicateCheckResult?.existing_application}
						{@const existing = duplicateCheckResult.existing_application}
						<div
							class="p-5 bg-amber-50 border border-amber-200 rounded-xl mb-6 text-left"
							transition:fade={{ duration: 200 }}
						>
							<div class="flex items-start gap-3 mb-4 text-left">
								<svg
									xmlns="http://www.w3.org/2000/svg"
									class="h-6 w-6 text-amber-600 shrink-0 mt-0.5"
									fill="none"
									viewBox="0 0 24 24"
									stroke="currentColor"
								>
									<path
										stroke-linecap="round"
										stroke-linejoin="round"
										stroke-width="2"
										d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-2.5L13.732 4c-.77-.833-1.964-.833-2.732 0L4.072 16.5c-.77.833.192 2.5 1.732 2.5z"
									/>
								</svg>
								<div>
									<h3 class="font-bold text-amber-900 text-base leading-snug">
										{$_('main.duplicate_title', {
											default: $_('main.duplicate_title', {
												default: 'You already have an application for this job posting'
											})
										})}
									</h3>
									<p class="text-sm text-amber-700 mt-1 leading-normal">
										{$_('main.duplicate_text', {
											default: $_('main.duplicate_text', {
												default:
													'The URL you entered matches an existing application in your dashboard. What would you like to do?'
											})
										})}
									</p>
								</div>
							</div>

							<!-- Existing application summary -->
							<div class="bg-white rounded-lg border border-amber-200 p-4 mb-4 space-y-2 text-left">
								<div class="flex items-center justify-between">
									<div>
										<span class="text-xs font-semibold text-slate-500 uppercase tracking-wider"
											>{$_('main.existing_application', {
												default: $_('main.existing_application', {
													default: 'Existing Application'
												})
											})}</span
										>
									</div>
									<span
										class="text-xs font-bold px-2 py-1 rounded-full capitalize {existing.status ===
										'applied'
											? 'bg-blue-100 text-blue-700'
											: existing.status === 'interview'
												? 'bg-green-100 text-green-700'
												: existing.status === 'waiting'
													? 'bg-yellow-100 text-yellow-700'
													: existing.status === 'accepted'
														? 'bg-emerald-100 text-emerald-700'
														: existing.status === 'refused'
															? 'bg-red-100 text-red-700'
															: 'bg-gray-100 text-gray-700'}"
									>
										{$_(`status.${existing.status}`, { default: existing.status })}
									</span>
								</div>
								<p class="font-bold text-slate-900 leading-tight">{existing.job_title}</p>
								<p class="text-sm text-slate-500">{existing.company}</p>
								<p class="text-xs text-slate-400">
									{$_('main.created', { default: $_('main.created', { default: 'Created' }) })}
									{formatDate(existing.created_at)}
								</p>
							</div>

							<!-- Action buttons -->
							<div class="flex flex-wrap gap-3">
								<button
									on:click={handleProceedDuplicate}
									class="bg-[#0369A1] hover:bg-[#0284C7] text-white px-6 py-2.5 rounded-xl font-bold transition-all shadow-lg hover:shadow-xl flex items-center gap-2 text-sm"
								>
									{$_('main.update_regenerate', {
										default: $_('main.update_regenerate', { default: 'Update & Regenerate' })
									})}
								</button>
								<button
									on:click={handleCancelDuplicate}
									class="px-6 py-2.5 rounded-xl font-semibold border border-slate-300 text-slate-700 hover:bg-slate-50 transition-colors text-sm"
								>
									{$_('main.cancel', { default: $_('main.cancel', { default: 'Cancel' }) })}
								</button>
							</div>
						</div>
					{:else}
						<div class="relative">
							<input
								type="url"
								bind:value={jobUrl}
								placeholder={$_('main.url_example', {
									default: 'e.g. https://www.linkedin.com/jobs/view/...'
								})}
								class="input pr-12"
								disabled={isParsing || isCheckingDuplicate}
							/>
							{#if isParsing || isCheckingDuplicate}
								<div class="absolute right-4 top-1/2 -translate-y-1/2">
									<svg
										class="animate-spin h-5 w-5 text-[#0369A1]"
										xmlns="http://www.w3.org/2000/svg"
										fill="none"
										viewBox="0 0 24 24"
									>
										<circle
											class="opacity-25"
											cx="12"
											cy="12"
											r="10"
											stroke="currentColor"
											stroke-width="4"
										></circle>
										<path
											class="opacity-75"
											fill="currentColor"
											d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
										></path>
									</svg>
								</div>
							{/if}

							{#if jobData && !isManualInput}
								<div
									class="mt-4 p-4 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] flex items-center justify-between"
								>
									<div>
										<div class="text-[10px] font-bold uppercase tracking-wider text-[#64748B] mb-1">
											{$_('main.parsed_position', { default: 'Parsed Position' })}
										</div>
										<div class="font-semibold text-[#0F172A]">{jobData.title}</div>
										<div class="text-sm text-[#334155]">{jobData.company}</div>
									</div>
									<div class="bg-green-100 p-1.5 rounded-full">
										<svg
											xmlns="http://www.w3.org/2000/svg"
											class="h-5 w-5 text-green-600"
											fill="none"
											viewBox="0 0 24 24"
											stroke="currentColor"
										>
											<path
												stroke-linecap="round"
												stroke-linejoin="round"
												stroke-width="2"
												d="M5 13l4 4L19 7"
											/>
										</svg>
									</div>
								</div>
							{/if}
						</div>
					{/if}

					<div class="pt-2 border-t border-[#E2E8F0]">
						<details class="group">
							<summary
								class="flex justify-between items-center py-4 cursor-pointer text-[#334155] hover:text-[#0F172A] transition-colors focus:outline-none"
							>
								<div class="flex items-center gap-3">
									<span class="text-sm font-semibold"
										>{$_('main.personalize_letter', { default: 'Personalize your letter' })}</span
									>
								</div>

								<svg
									xmlns="http://www.w3.org/2000/svg"
									class="h-5 w-5 transition-transform duration-200 group-open:rotate-180"
									fill="none"
									viewBox="0 0 24 24"
									stroke="currentColor"
								>
									<path
										stroke-linecap="round"
										stroke-linejoin="round"
										stroke-width="2"
										d="M19 9l-7 7-7-7"
									/>
								</svg>
							</summary>
							<div class="pb-6 space-y-6 animate-in fade-in slide-in-from-top-2">
								<!-- Source of Truth (LLM Context) -->
								<ContextPreview
									activeCVName={activeCV ? activeCV.name : null}
									contextSnippet={contextText}
									isAuthenticated={$auth.isAuthenticated}
								/>

								<div>
									<label
										for="letter-language"
										class="block text-sm font-semibold text-[#334155] mb-2"
										>{$_('main.cover_letter_language', { default: 'Cover Letter Language' })}</label
									>
									<p class="text-xs text-[#64748B] mb-3">
										{$_('main.cover_letter_language_desc', {
											default: 'Choose the language for the generated cover letter.'
										})}
									</p>
									<select
										id="letter-language"
										value={language}
										on:change={handleLanguageSelect}
										class="w-full px-4 py-3 rounded-lg border border-[#E2E8F0] bg-white text-[#0F172A] focus:border-[#0369A1] focus:ring-2 focus:ring-[#0369A1]/20 outline-none transition-all text-sm mb-6"
									>
										<option value="english"
											>{$_('main.lang_english', {
												default: $_('main.lang_english', { default: 'English' })
											})}</option
										>
										<option value="german"
											>{$_('main.lang_german', {
												default: $_('main.lang_german', { default: 'German' })
											})}</option
										>
										<option value="french"
											>{$_('main.lang_french', {
												default: $_('main.lang_french', { default: 'French' })
											})}</option
										>
										<option value="spanish"
											>{$_('main.lang_spanish', {
												default: $_('main.lang_spanish', { default: 'Spanish' })
											})}</option
										>
									</select>
								</div>

								<div>
									<label
										for="custom-instructions"
										class="block text-sm font-semibold text-[#334155] mb-2"
										>{$_('main.custom_guidance', { default: 'Custom Guidance' })}</label
									>
									<p class="text-xs text-[#64748B] mb-3">
										{$_('main.custom_guidance_desc', {
											default:
												'Add specific instructions for the AI (e.g., "Focus on my leadership experience").'
										})}
									</p>
									<textarea
										id="custom-instructions"
										bind:value={customInstructions}
										placeholder={$_('main.guidance_hint', {
											default: $_('main.guidance_hint', {
												default: 'Optional: Enter custom instructions here...'
											})
										})}
										class="w-full px-4 py-3 rounded-lg border border-[#E2E8F0] focus:border-[#0369A1] focus:ring-2 focus:ring-[#0369A1]/20 outline-none transition-all resize-y min-h-[80px] text-sm"
									></textarea>
								</div>

								<div>
									<label
										for="file-upload-section"
										class="block text-sm font-semibold text-[#334155] mb-2"
										>{$_('main.upload_info', { default: 'Upload info' })}</label
									>
									<p class="text-xs text-[#64748B] mb-3">
										{$_('main.upload_info_desc', {
											default:
												'Upload information about yourself so that we can personalize your cover letter (for example, your CV).'
										})}
									</p>
									<div class="flex items-center gap-4">
										<input
											type="file"
											id="file-upload-section"
											accept="image/*,.pdf"
											on:change={handleFileUpload}
											class="hidden"
											disabled={isParsing || activeCV}
										/>
										<label
											for="file-upload-section"
											class="btn btn-secondary text-sm cursor-pointer flex items-center gap-2 {activeCV
												? 'opacity-50 cursor-not-allowed grayscale'
												: ''}"
										>
											<svg
												xmlns="http://www.w3.org/2000/svg"
												class="h-4 w-4"
												fill="none"
												viewBox="0 0 24 24"
												stroke="currentColor"
											>
												<path
													stroke-linecap="round"
													stroke-linejoin="round"
													stroke-width="2"
													d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-8l-4-4m0 0L8 8m4-4v12"
												/>
											</svg>
											{$_('main.choose_file', {
												default: $_('main.choose_file', { default: 'Choose File' })
											})}
										</label>
										{#if imageFile || contextFilename}
											<span class="text-sm font-medium text-green-600 flex items-center gap-1">
												<svg
													xmlns="http://www.w3.org/2000/svg"
													class="h-4 w-4"
													fill="none"
													viewBox="0 0 24 24"
													stroke="currentColor"
												>
													<path
														stroke-linecap="round"
														stroke-linejoin="round"
														stroke-width="2"
														d="M5 13l4 4L19 7"
													/>
												</svg>
												{imageFile ? $_('main.image', { default: 'Image' }) : 'PDF'}
												{$_('main.selected', {
													default: $_('main.selected', { default: 'Selected' })
												})}
											</span>
										{/if}
									</div>

									{#if imagePreview}
										<div class="mt-4 inline-block p-1 border border-[#E2E8F0] rounded-lg">
											<img
												src={imagePreview}
												alt={$_('main.preview', { default: 'Preview' })}
												class="w-24 h-24 object-cover rounded-md"
											/>
										</div>
									{/if}
								</div>
							</div>
						</details>
					</div>

					{#if !showDuplicateWarning}
						<button
							on:click={() => {
								if (isManualInput) {
									handleManualSubmit();
								} else if (jobData) {
									step.set(2);
								} else {
									handleParseJob(true);
								}
							}}
							disabled={(!isManualInput && (isParsing || isCheckingDuplicate || !jobUrl)) ||
								(isManualInput && (!manualTitle || !manualCompany || !manualDescription))}
							class="btn btn-primary w-full py-4 text-lg"
						>
							{isParsing || isCheckingDuplicate
								? $_('main.analyzing_position', { default: 'Analyzing Position...' })
								: $_('main.next_step', { default: 'Next Step' })}
						</button>
					{/if}
				</div>
			</div>
		{/if}

		<!-- Step 2: Review & Generate -->
		{#if $step === 2 && jobData}
			<div class="card">
				<div class="mb-8">
					<h2 class="text-2xl font-bold text-[#0F172A] mb-2">
						{$_('main.review_position', { default: 'Review Position' })}
					</h2>
					<p class="text-[#334155] text-sm">
						{$_('main.verify_details', {
							default: 'Verify the details before generating your letter.'
						})}
					</p>
				</div>

				<div class="space-y-6 mb-10">
					<div class="grid grid-cols-1 md:grid-cols-2 gap-6">
						<div
							class="p-4 rounded-md bg-white border border-[#E2E8F0] focus-within:border-[#0369A1] transition-colors"
						>
							<label
								for="edit-role"
								class="block text-[10px] font-bold uppercase tracking-wider text-[#64748B] mb-2"
							>
								{$_('main.role', { default: 'Role' })}
							</label>
							<input
								id="edit-role"
								type="text"
								disabled={isGenerating}
								bind:value={editableJobTitle}
								class="w-full bg-transparent border-none p-0 text-lg font-bold text-[#0F172A] focus:ring-0 outline-none"
								placeholder={$_('main.job_title', {
									default: $_('main.job_title', { default: 'Job Title' })
								})}
							/>
						</div>
						<div
							class="p-4 rounded-md bg-white border border-[#E2E8F0] focus-within:border-[#0369A1] transition-colors"
						>
							<label
								for="edit-company"
								class="block text-[10px] font-bold uppercase tracking-wider text-[#64748B] mb-2"
							>
								{$_('main.company', { default: 'Company' })}
							</label>
							<input
								id="edit-company"
								type="text"
								disabled={isGenerating}
								bind:value={editableCompany}
								class="w-full bg-transparent border-none p-0 text-lg font-bold text-[#0F172A] focus:ring-0 outline-none"
								placeholder={$_('main.company_name', {
									default: $_('main.company_name', { default: 'Company Name' })
								})}
							/>
						</div>
					</div>

					<details class="group border border-[#E2E8F0] rounded-md overflow-hidden transition-all">
						<summary
							class="flex justify-between items-center p-4 cursor-pointer bg-white hover:bg-[#F8FAFC] transition-colors focus:outline-none"
						>
							<span class="text-sm font-semibold text-[#334155]"
								>{$_('main.full_job_desc', { default: 'Full Job Description' })}</span
							>
							<svg
								xmlns="http://www.w3.org/2000/svg"
								class="h-5 w-5 transition-transform duration-200 group-open:rotate-180"
								fill="none"
								viewBox="0 0 24 24"
								stroke="currentColor"
							>
								<path
									stroke-linecap="round"
									stroke-linejoin="round"
									stroke-width="2"
									d="M19 9l-7 7-7-7"
								/>
							</svg>
						</summary>
						<div class="p-4 border-t border-[#E2E8F0] bg-white">
							<textarea
								id="edit-job-description"
								disabled={isGenerating}
								bind:value={editableJobDescription}
								on:input={() => {
									if (jobData) {
										jobData.description = editableJobDescription;
										jobData.full_description = editableJobDescription;
									}
								}}
								rows="10"
								class="w-full p-3 border border-[#CBD5E1] rounded-md text-sm text-[#334155] leading-relaxed focus:ring-2 focus:ring-[#0284C7] focus:border-transparent outline-none resize-y"
								placeholder={$_('main.edit_description_hint', {
									default: $_('main.edit_description_hint', {
										default: 'Edit job description here...'
									})
								})}
							></textarea>
						</div>
					</details>

					{#if jobData.requirements.length > 0}
						<details
							class="group border border-[#E2E8F0] rounded-md overflow-hidden transition-all bg-white"
						>
							<summary
								class="flex justify-between items-center p-4 cursor-pointer hover:bg-[#F8FAFC] transition-colors focus:outline-none list-none"
							>
								<span class="text-[10px] font-bold uppercase tracking-wider text-[#64748B]">
									{$_('main.key_requirements', { default: 'Key Requirements Detected' })}
								</span>
								<svg
									xmlns="http://www.w3.org/2000/svg"
									class="h-5 w-5 text-[#64748B] transition-transform duration-200 group-open:rotate-180"
									fill="none"
									viewBox="0 0 24 24"
									stroke="currentColor"
								>
									<path
										stroke-linecap="round"
										stroke-linejoin="round"
										stroke-width="2"
										d="M19 9l-7 7-7-7"
									/>
								</svg>
							</summary>
							<div class="p-6 border-t border-[#E2E8F0]">
								<div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
									{#each jobData.requirements as req}
										<div class="flex items-start gap-2 text-sm text-[#334155]">
											<svg
												xmlns="http://www.w3.org/2000/svg"
												class="h-4 w-4 text-[#0369A1] shrink-0 mt-0.5"
												fill="none"
												viewBox="0 0 24 24"
												stroke="currentColor"
											>
												<path
													stroke-linecap="round"
													stroke-linejoin="round"
													stroke-width="2"
													d="M5 13l4 4L19 7"
												/>
											</svg>
											<span>{req}</span>
										</div>
									{/each}
								</div>
							</div>
						</details>
					{/if}
				</div>

				<div class="flex flex-col sm:flex-row gap-4">
					<button
						on:click={() => step.set(1)}
						class="btn btn-secondary sm:flex-1 py-4"
						disabled={isGenerating}
					>
						{$_('main.back', { default: 'Back' })}
					</button>
					<button
						on:click={() =>
							coverLetter && !isJobDescEdited ? step.set(3) : handleGenerateCoverLetter()}
						disabled={isGenerating}
						class="btn btn-primary sm:flex-[2] py-4 flex items-center justify-center gap-3"
					>
						{#if isGenerating}
							<svg
								class="animate-spin h-5 w-5 text-white"
								xmlns="http://www.w3.org/2000/svg"
								fill="none"
								viewBox="0 0 24 24"
							>
								<circle
									class="opacity-25"
									cx="12"
									cy="12"
									r="10"
									stroke="currentColor"
									stroke-width="4"
								></circle>
								<path
									class="opacity-75"
									fill="currentColor"
									d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
								></path>
							</svg>
							{$_('main.crafting', {
								default: $_('main.crafting', { default: 'Crafting Your Letter...' })
							})}
						{:else if coverLetter && isJobDescEdited}
							<svg
								xmlns="http://www.w3.org/2000/svg"
								class="h-5 w-5"
								fill="none"
								viewBox="0 0 24 24"
								stroke="currentColor"
							>
								<path
									stroke-linecap="round"
									stroke-linejoin="round"
									stroke-width="2"
									d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"
								/>
							</svg>
							{$_('main.regenerate', {
								default: $_('main.regenerate', { default: 'Regenerate Cover Letter' })
							})}
						{:else if coverLetter}
							{$_('main.review_draft', {
								default: $_('main.review_draft', { default: 'Review Draft' })
							})}
						{:else}
							<svg
								xmlns="http://www.w3.org/2000/svg"
								class="h-5 w-5"
								fill="none"
								viewBox="0 0 24 24"
								stroke="currentColor"
							>
								<path
									stroke-linecap="round"
									stroke-linejoin="round"
									stroke-width="2"
									d="M13 10V3L4 14h7v7l9-11h-7z"
								/>
							</svg>
							{$_('main.generate_btn', { default: 'Generate Cover Letter' })}
						{/if}
					</button>
				</div>

				{#if isGenerating && generationProgress.length > 0}
					<div
						class="mt-8 p-6 bg-[#F8FAFC] rounded-2xl border border-[#E2E8F0] shadow-sm"
						transition:fade={{ duration: 300 }}
					>
						<h3
							class="text-sm font-bold text-[#475569] uppercase tracking-wider mb-4 flex items-center gap-2"
						>
							<span class="relative flex h-2 w-2">
								<span
									class="animate-ping absolute inline-flex h-full w-full rounded-full bg-blue-400 opacity-75"
								></span>
								<span class="relative inline-flex rounded-full h-2 w-2 bg-blue-500"></span>
							</span>
							{$_('main.writing_letter', { default: 'Writing your letter' })}
						</h3>
						<div class="space-y-3">
							{#each generationProgress as progressItem, i}
								<div
									class="flex items-start gap-3 text-sm text-[#334155]"
									transition:fade={{ duration: 200 }}
								>
									<div class="mt-1">
										{#if i === generationProgress.length - 1 && isGenerating}
											<div
												class="w-4 h-4 rounded-full border-2 border-blue-500 border-t-transparent animate-spin"
											></div>
										{:else}
											<svg
												class="w-4 h-4 text-green-500"
												fill="none"
												stroke="currentColor"
												viewBox="0 0 24 24"
											>
												<path
													stroke-linecap="round"
													stroke-linejoin="round"
													stroke-width="3"
													d="M5 13l4 4L19 7"
												/>
											</svg>
										{/if}
									</div>
									<span
										class={i === generationProgress.length - 1
											? 'font-medium text-[#0F172A]'
											: 'opacity-60'}
									>
										{$_(`progress.${progressItem.status}`, { default: progressItem.message })}
									</span>
								</div>
							{/each}
						</div>
					</div>
				{/if}
			</div>
		{/if}

		<!-- Step 3: Result -->
		{#if $step === 3 && (coverLetter || isEditing)}
			<div class="card relative">
				<div class="flex justify-between items-end mb-8 border-b border-[#E2E8F0] pb-6">
					<div>
						<h2 class="text-2xl font-bold text-[#0F172A] mb-1">
							{$_('main.your_cover_letter', { default: 'Your Cover Letter' })}
						</h2>
						<p class="text-[#334155] text-sm">
							{$_('main.review_edit_download', {
								default: 'Review, edit, and download your personalized draft.'
							})}
						</p>
					</div>

					<div class="relative">
						<button
							id="settings-btn"
							on:click={toggleSettings}
							class="p-2.5 rounded-md hover:bg-[#F1F5F9] transition-colors text-[#64748B] hover:text-[#0369A1] focus:outline-none border border-[#E2E8F0]"
							title={$_('main.letter_settings', {
								default: $_('main.letter_settings', { default: 'Letter Settings' })
							})}
						>
							<svg
								xmlns="http://www.w3.org/2000/svg"
								class="h-5 w-5"
								fill="none"
								viewBox="0 0 24 24"
								stroke="currentColor"
							>
								<path
									stroke-linecap="round"
									stroke-linejoin="round"
									stroke-width="2"
									d="M12 6V4m0 2a2 2 0 100 4m0-4a2 2 0 110 4m-6 8a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4m6 6v10m6-2a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4"
								/>
							</svg>
						</button>

						{#if showSettings}
							<div
								id="settings-menu"
								class="absolute right-0 mt-3 w-72 rounded-lg shadow-xl bg-white ring-1 ring-[#0F172A] ring-opacity-5 z-50 p-6 animate-in fade-in zoom-in-95"
								transition:fade
							>
								<h3 class="text-sm font-bold text-[#0F172A] mb-4">
									{$_('main.letter_preferences', {
										default: $_('main.letter_preferences', { default: 'Letter Preferences' })
									})}
								</h3>

								<div class="space-y-4">
									<div>
										<span
											class="block text-[10px] font-bold uppercase tracking-wider text-[#64748B] mb-2"
											>{$_('main.language_format', {
												default: $_('main.language_format', { default: 'Language & Format' })
											})}</span
										>
										<p class="text-[11px] text-[#94A3B8] mb-3 leading-relaxed">
											{$_('main.language_format_desc', {
												default: 'Sets the language of the letter and the PDF format.'
											})}
										</p>
										<div class="flex flex-col gap-2">
											<button
												id="format-british"
												type="button"
												on:click={() => {
													selectedFormat = 'british';
													invalidatePdf();
												}}
												class="flex items-center gap-3 w-full px-3 py-2.5 rounded-lg border text-left transition-all {selectedFormat ===
												'british'
													? 'border-[#0369A1] bg-[#EFF6FF] text-[#0369A1]'
													: 'border-[#E2E8F0] bg-white text-[#334155] hover:bg-[#F8FAFC]'}"
											>
												<span class="text-xl leading-none select-none">🇬🇧</span>
												<div class="flex-1 min-w-0">
													<div class="text-sm font-semibold leading-tight">British English</div>
													<div class="text-[11px] text-[#64748B] mt-0.5">
														{$_('main.british_desc', {
															default: $_('main.british_desc', {
																default: 'Standard business format'
															})
														})}
													</div>
												</div>
												{#if selectedFormat === 'british'}
													<svg
														xmlns="http://www.w3.org/2000/svg"
														class="h-4 w-4 text-[#0369A1] shrink-0"
														viewBox="0 0 20 20"
														fill="currentColor"
													>
														<path
															fill-rule="evenodd"
															d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z"
															clip-rule="evenodd"
														/>
													</svg>
												{/if}
											</button>
											<button
												id="format-german"
												type="button"
												on:click={() => {
													selectedFormat = 'german';
													invalidatePdf();
												}}
												class="flex items-center gap-3 w-full px-3 py-2.5 rounded-lg border text-left transition-all {selectedFormat ===
												'german'
													? 'border-[#0369A1] bg-[#EFF6FF] text-[#0369A1]'
													: 'border-[#E2E8F0] bg-white text-[#334155] hover:bg-[#F8FAFC]'}"
											>
												<span class="text-xl leading-none select-none">🇩🇪</span>
												<div class="flex-1 min-w-0">
													<div class="text-sm font-semibold leading-tight">Deutsch</div>
													<div class="text-[11px] text-[#64748B] mt-0.5">
														DIN 5008 · Bewerbungsschreiben
													</div>
												</div>
												{#if selectedFormat === 'german'}
													<svg
														xmlns="http://www.w3.org/2000/svg"
														class="h-4 w-4 text-[#0369A1] shrink-0"
														viewBox="0 0 20 20"
														fill="currentColor"
													>
														<path
															fill-rule="evenodd"
															d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z"
															clip-rule="evenodd"
														/>
													</svg>
												{/if}
											</button>
											<button
												id="format-french"
												type="button"
												on:click={() => {
													selectedFormat = 'french';
													invalidatePdf();
												}}
												class="flex items-center gap-3 w-full px-3 py-2.5 rounded-lg border text-left transition-all {selectedFormat ===
												'french'
													? 'border-[#0369A1] bg-[#EFF6FF] text-[#0369A1]'
													: 'border-[#E2E8F0] bg-white text-[#334155] hover:bg-[#F8FAFC]'}"
											>
												<span class="text-xl leading-none select-none">🇫🇷</span>
												<div class="flex-1 min-w-0">
													<div class="text-sm font-semibold leading-tight">Français</div>
													<div class="text-[11px] text-[#64748B] mt-0.5">
														Motivation · Format standard
													</div>
												</div>
												{#if selectedFormat === 'french'}
													<svg
														xmlns="http://www.w3.org/2000/svg"
														class="h-4 w-4 text-[#0369A1] shrink-0"
														viewBox="0 0 20 20"
														fill="currentColor"
													>
														<path
															fill-rule="evenodd"
															d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z"
															clip-rule="evenodd"
														/>
													</svg>
												{/if}
											</button>
										</div>
									</div>
								</div>
							</div>
						{/if}
					</div>
				</div>

				<div
					class="bg-[#F8FAFC] rounded-lg p-8 md:p-12 mb-10 border border-[#E2E8F0] shadow-inner relative overflow-hidden"
				>
					<div class="absolute top-0 left-0 w-1 h-full bg-[#0369A1]/20"></div>
					<!-- Live Header Preview -->
					<div
						class="mb-8 {['german', 'french'].includes(selectedFormat)
							? 'font-sans'
							: 'font-serif'}"
					>
						<!-- Line 1: Name -->
						<div class="text-base font-bold text-gray-900 mb-0.5 relative group w-fit">
							{#if isEditingName}
								<div class="flex items-center space-x-2">
									<input
										type="text"
										bind:value={editableName}
										class="input py-1 px-2 text-base font-bold w-full"
									/>
									<button
										on:click={() => {
											isEditingName = false;
											invalidatePdf();
										}}
										class="p-1 text-green-600 hover:bg-green-50 rounded"
										title={$_('main.save', { default: $_('main.save', { default: 'Save' }) })}
									>
										✓
									</button>
									<button
										on:click={() => (isEditingName = false)}
										class="p-1 text-red-500 hover:bg-red-50 rounded"
										title={$_('main.cancel', { default: $_('main.cancel', { default: 'Cancel' }) })}
									>
										✕
									</button>
								</div>
							{:else}
								<div class="pr-8">
									{editableName || '[Your Name]'}
									<button
										on:click={() => (isEditingName = true)}
										class="absolute right-0 top-0.5 p-1 text-gray-400 hover:text-primary-600 opacity-0 group-hover:opacity-100 transition-opacity"
										title={$_('main.edit_name', {
											default: $_('main.edit_name', { default: 'Edit Name' })
										})}
									>
										<svg
											xmlns="http://www.w3.org/2000/svg"
											class="h-4 w-4"
											viewBox="0 0 20 20"
											fill="currentColor"
										>
											<path
												d="M13.586 3.586a2 2 0 112.828 2.828l-.793.793-2.828-2.828.793-.793zM11.379 5.793L3 14.172V17h2.828l8.38-8.379-2.83-2.828z"
											/>
										</svg>
									</button>
								</div>
							{/if}
						</div>

						<!-- Line 2: Address -->
						<div class="text-base text-gray-900 mb-0.5">
							{#if addressStreet}
								{addressStreet}, {addressPostcode}
								{addressCity}
								{#if addressCountry}, {addressCountry}{/if}
							{:else if address}
								{address}
							{:else}
								<span class="text-gray-400 italic text-sm"
									>{$_('main.address_missing', {
										default: $_('main.address_missing', { default: '[Address not set]' })
									})}</span
								>
							{/if}
						</div>

						<!-- Line 3: Contact Info -->
						<div class="text-base text-gray-900 mb-6 pb-6 border-b border-gray-100">
							{#if email}<span>{email}</span>{/if}
							{#if email && phone}<span> | </span>{/if}
							{#if phone}<span>{phone}</span>{/if}
							{#if !email && !phone}
								<span class="text-gray-400 italic text-sm"
									>{$_('main.contact_missing', {
										default: $_('main.contact_missing', { default: '[Contact info not set]' })
									})}</span
								>
							{/if}
						</div>

						{#if selectedFormat === 'british'}
							<!-- British Layout: Date then Recipient -->
							<div class="text-gray-800 mb-6 relative group w-fit ml-auto">
								{#if isEditingDate}
									<div class="flex items-center space-x-2 justify-end">
										<input
											type="text"
											bind:value={editableDate}
											on:input={() => (isDateManuallyEdited = true)}
											class="input py-1 px-2 text-right w-48"
										/>
										<button
											on:click={() => {
												isEditingDate = false;
												invalidatePdf();
											}}
											class="p-1 text-green-600 hover:bg-green-50 rounded">✓</button
										>
										<button
											on:click={() => (isEditingDate = false)}
											class="p-1 text-red-500 hover:bg-red-50 rounded">✕</button
										>
									</div>
								{:else}
									<div class="pl-8">
										{editableDate || '[Date]'}
										<button
											on:click={() => (isEditingDate = true)}
											class="absolute -left-2 top-0 p-1 text-gray-400 hover:text-primary-600 opacity-0 group-hover:opacity-100 transition-opacity"
											title={$_('main.edit_date', {
												default: $_('main.edit_date', { default: 'Edit Date' })
											})}
										>
											<svg
												xmlns="http://www.w3.org/2000/svg"
												class="h-4 w-4"
												viewBox="0 0 20 20"
												fill="currentColor"
											>
												<path
													d="M13.586 3.586a2 2 0 112.828 2.828l-.793.793-2.828-2.828.793-.793zM11.379 5.793L3 14.172V17h2.828l8.38-8.379-2.83-2.828z"
												/>
											</svg>
										</button>
									</div>
								{/if}
							</div>

							<div class="mb-6">
								<div class="text-base font-bold text-gray-900 mb-0.5">
									{editableCompany || jobData?.company || '[Company]'}
								</div>
								<div class="text-base text-gray-900 italic">
									{editableJobTitle || jobData?.title || '[Role]'}
								</div>
							</div>
						{:else if selectedFormat === 'french'}
							<!-- French Layout: Recipient Right, then Date Right -->
							<div class="mb-6 flex flex-col items-end">
								<div class="text-base font-bold text-gray-900 mb-0.5">
									{editableCompany || jobData?.company || '[Company]'}
								</div>
								<div class="text-base text-gray-900 italic">
									{editableJobTitle || jobData?.title || '[Role]'}
								</div>
							</div>

							<div class="text-gray-800 mb-10 relative group w-fit ml-auto">
								{#if isEditingDate}
									<div class="flex items-center space-x-2 justify-end">
										<input
											type="text"
											bind:value={editableDate}
											on:input={() => (isDateManuallyEdited = true)}
											class="input py-1 px-2 text-right w-48"
										/>
										<button
											on:click={() => {
												isEditingDate = false;
												invalidatePdf();
											}}
											class="p-1 text-green-600 hover:bg-green-50 rounded">✓</button
										>
										<button
											on:click={() => (isEditingDate = false)}
											class="p-1 text-red-500 hover:bg-red-50 rounded">✕</button
										>
									</div>
								{:else}
									<div class="pl-8">
										{editableDate || '[Lieu et Date]'}
										<button
											on:click={() => (isEditingDate = true)}
											class="absolute -left-2 top-0 p-1 text-gray-400 hover:text-primary-600 opacity-0 group-hover:opacity-100 transition-opacity"
											title={$_('main.edit_date', {
												default: $_('main.edit_date', { default: 'Edit Date' })
											})}
										>
											<svg
												xmlns="http://www.w3.org/2000/svg"
												class="h-4 w-4"
												viewBox="0 0 20 20"
												fill="currentColor"
											>
												<path
													d="M13.586 3.586a2 2 0 112.828 2.828l-.793.793-2.828-2.828.793-.793zM11.379 5.793L3 14.172V17h2.828l8.38-8.379-2.83-2.828z"
												/>
											</svg>
										</button>
									</div>
								{/if}
							</div>
						{:else}
							<!-- German DIN 5008 Layout: Recipient then Date -->
							<div class="mb-6">
								<div class="text-base font-bold text-gray-900 mb-0.5">
									{editableCompany || jobData?.company || '[Company]'}
								</div>
								<div class="text-base text-gray-900 italic">
									{editableJobTitle || jobData?.title || '[Role]'}
								</div>
							</div>

							<div class="text-gray-800 mb-6 relative group w-fit ml-auto">
								{#if isEditingDate}
									<div class="flex items-center space-x-2 justify-end">
										<input
											type="text"
											bind:value={editableDate}
											on:input={() => (isDateManuallyEdited = true)}
											class="input py-1 px-2 text-right w-48"
										/>
										<button
											on:click={() => {
												isEditingDate = false;
												invalidatePdf();
											}}
											class="p-1 text-green-600 hover:bg-green-50 rounded">✓</button
										>
										<button
											on:click={() => (isEditingDate = false)}
											class="p-1 text-red-500 hover:bg-red-50 rounded">✕</button
										>
									</div>
								{:else}
									<div class="pl-8">
										{editableDate || '[Date]'}
										<button
											on:click={() => (isEditingDate = true)}
											class="absolute -left-2 top-0 p-1 text-gray-400 hover:text-primary-600 opacity-0 group-hover:opacity-100 transition-opacity"
											title={$_('main.edit_date', {
												default: $_('main.edit_date', { default: 'Edit Date' })
											})}
										>
											<svg
												xmlns="http://www.w3.org/2000/svg"
												class="h-4 w-4"
												viewBox="0 0 20 20"
												fill="currentColor"
											>
												<path
													d="M13.586 3.586a2 2 0 112.828 2.828l-.793.793-2.828-2.828.793-.793zM11.379 5.793L3 14.172V17h2.828l8.38-8.379-2.83-2.828z"
												/>
											</svg>
										</button>
									</div>
								{/if}
							</div>
						{/if}

						<div
							class="text-gray-800 mb-8 {['german', 'french'].includes(selectedFormat)
								? 'font-sans font-bold'
								: 'font-serif font-semibold'} relative group w-fit"
						>
							{#if isEditingSubject}
								<div class="flex items-center space-x-2">
									<input
										type="text"
										bind:value={editableSubject}
										on:input={() => (isSubjectManuallyEdited = true)}
										class="input py-1 px-2 w-full font-semibold"
									/>
									<button
										on:click={() => {
											isEditingSubject = false;
											invalidatePdf();
										}}
										class="p-1 text-green-600 hover:bg-green-50 rounded"
									>
										✓
									</button>
									<button
										on:click={() => (isEditingSubject = false)}
										class="p-1 text-red-500 hover:bg-red-50 rounded"
									>
										✕
									</button>
								</div>
							{:else}
								<div class="pr-8">
									{editableSubject || '[Subject]'}
									<button
										on:click={() => (isEditingSubject = true)}
										class="absolute right-0 top-0 p-1 text-gray-400 hover:text-primary-600 opacity-0 group-hover:opacity-100 transition-opacity"
										title={$_('main.edit_subject', {
											default: $_('main.edit_subject', { default: 'Edit Subject' })
										})}
									>
										<svg
											xmlns="http://www.w3.org/2000/svg"
											class="h-4 w-4"
											viewBox="0 0 20 20"
											fill="currentColor"
										>
											<path
												d="M13.586 3.586a2 2 0 112.828 2.828l-.793.793-2.828-2.828.793-.793zM11.379 5.793L3 14.172V17h2.828l8.38-8.379-2.83-2.828z"
											/>
										</svg>
									</button>
								</div>
							{/if}
						</div>
					</div>

					{#if unverifiedFacts.length > 0}
						<div
							role="alert"
							class="mb-8 p-4 rounded-md border border-[#FCD34D] bg-[#FFFBEB] text-sm text-[#92400E]"
						>
							{$_('main.unverified_facts', {
								default:
									'Please check these details. They are not in your CV or the job description:'
							})}
							<strong>{unverifiedFacts.join(', ')}</strong>
						</div>
					{/if}

					{#if !isEditing}
						<div class="mb-6 flex flex-wrap items-center gap-3 text-sm">
							{#each rewriteActions as [action, label]}
								<button
									on:click={() => handleRewrite(action)}
									disabled={rewriting !== null}
									class="px-4 py-2 rounded-full border border-[#E2E8F0] bg-white font-semibold text-[#334155] hover:border-[#0369A1] hover:text-[#0369A1] disabled:opacity-50 transition-colors"
								>
									{label}
								</button>
							{/each}
							{#if allCoverLetters[currentVersionIndex]?.history?.length}
								<button
									on:click={handleUndoRewrite}
									disabled={rewriting !== null}
									class="px-2 py-2 font-semibold text-[#0369A1] hover:underline disabled:opacity-50"
								>
									{$_('main.undo', { default: 'Undo' })}
								</button>
							{/if}
							{#if rewriting !== null}
								<span role="status" class="text-[#64748B]">
									{$_('main.rewriting', { default: 'Rewriting...' })}
								</span>
							{/if}
						</div>
						{#if rewriteError}
							<p role="alert" class="mb-6 text-sm text-red-700">{rewriteError}</p>
						{/if}
					{/if}

					<!-- Content Area -->
					<div
						class="prose max-w-none {selectedFormat === 'german'
							? 'font-sans'
							: 'font-serif'} relative"
					>
						{#if isEditing}
							<textarea
								value={coverLetter}
								on:input={(event) => editLetter(event.currentTarget.value)}
								aria-label={$_('main.edit_letter', { default: 'Edit Letter Content' })}
								class="w-full h-96 p-6 border border-[#0369A1] rounded-md bg-white font-serif text-lg leading-relaxed focus:ring-4 focus:ring-[#0369A1]/10 outline-none transition-all"
							></textarea>
							<div class="flex flex-wrap items-center justify-end gap-3 mt-6 font-sans">
								<span class="mr-auto text-sm text-[#64748B]">
									{$_('main.autosave_hint', { default: 'Changes are saved automatically.' })}
								</span>
								<button
									on:click={undoEdit}
									disabled={coverLetter === versionBeforeEdit?.text}
									class="px-4 py-2 text-sm font-semibold text-[#64748B] hover:text-[#0F172A] disabled:opacity-50"
								>
									{$_('main.undo_changes', { default: 'Undo changes' })}
								</button>
								<button on:click={closeEditor} class="btn btn-primary text-sm px-8">
									{$_('main.done', { default: 'Done' })}
								</button>
							</div>
						{:else}
							<div class="relative group min-h-[400px]">
								<button
									on:click={startEditing}
									disabled={rewriting !== null}
									class="absolute -top-6 -right-6 p-2.5 bg-white rounded-full shadow-lg border border-[#E2E8F0] text-[#64748B] hover:text-[#0369A1] opacity-0 group-hover:opacity-100 transition-all duration-200"
									title={$_('main.edit_letter', {
										default: $_('main.edit_letter', { default: 'Edit Letter Content' })
									})}
								>
									<svg
										xmlns="http://www.w3.org/2000/svg"
										class="h-4 w-4"
										fill="none"
										viewBox="0 0 24 24"
										stroke="currentColor"
									>
										<path
											stroke-linecap="round"
											stroke-linejoin="round"
											stroke-width="2"
											d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z"
										/>
									</svg>
								</button>
								{#each coverLetter.split('\n\n') as paragraph, index}
									<div class="group/paragraph relative mb-6 last:mb-0">
										<p
											class="text-[#0F172A] text-lg leading-relaxed whitespace-pre-line {rewriting ===
											`${index}`
												? 'opacity-40'
												: ''}"
										>
											{paragraph}
										</p>
										{#if isRewritable(paragraph)}
											<button
												on:click={() => handleRewrite('paragraph', index)}
												disabled={rewriting !== null}
												class="text-xs font-semibold text-[#0369A1] opacity-60 hover:underline hover:opacity-100 focus:opacity-100 group-hover/paragraph:opacity-100 disabled:opacity-30 transition-opacity"
											>
												{$_('main.rewrite_paragraph', { default: 'Rewrite this paragraph' })}
											</button>
										{/if}
									</div>
								{/each}
							</div>
						{/if}
					</div>
				</div>

				<!-- Header Edit Section -->
				<div class="mb-10">
					<details
						class="group border border-[#E2E8F0] rounded-lg overflow-hidden transition-all bg-white shadow-sm"
					>
						<summary
							class="flex justify-between items-center p-5 cursor-pointer hover:bg-[#F8FAFC] transition-colors focus:outline-none list-none"
						>
							<div class="flex items-center gap-3">
								<div class="p-2 rounded-md bg-[#F1F5F9] text-[#475569]">
									<svg
										xmlns="http://www.w3.org/2000/svg"
										class="h-5 w-5"
										fill="none"
										viewBox="0 0 24 24"
										stroke="currentColor"
									>
										<path
											stroke-linecap="round"
											stroke-linejoin="round"
											stroke-width="2"
											d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"
										/>
									</svg>
								</div>
								<h3 class="text-base font-bold text-[#0F172A]">
									{$_('main.edit_pdf_header', {
										default: $_('main.edit_pdf_header', { default: 'Edit PDF Header Information' })
									})}
								</h3>
							</div>
							<svg
								xmlns="http://www.w3.org/2000/svg"
								class="h-5 w-5 text-[#64748B] transition-transform duration-200 group-open:rotate-180"
								fill="none"
								viewBox="0 0 24 24"
								stroke="currentColor"
							>
								<path
									stroke-linecap="round"
									stroke-linejoin="round"
									stroke-width="2"
									d="M19 9l-7 7-7-7"
								/>
							</svg>
						</summary>
						<div class="p-8 border-t border-[#E2E8F0] space-y-8 bg-white">
							<div class="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
								<div>
									<label
										for="header-jobtitle"
										class="block text-[10px] font-bold uppercase tracking-wider text-[#64748B] mb-2"
										>{$_('main.job_title', {
											default: $_('main.job_title', { default: 'Job Title' })
										})}</label
									>
									<input
										id="header-jobtitle"
										type="text"
										bind:value={editableJobTitle}
										on:input={() => {
											invalidatePdf();
										}}
										class="input"
										disabled={isPdfGenerating}
									/>
								</div>
								<div>
									<label
										for="header-company"
										class="block text-[10px] font-bold uppercase tracking-wider text-[#64748B] mb-2"
										>{$_('main.company_name', {
											default: $_('main.company_name', { default: 'Company Name' })
										})}</label
									>
									<input
										id="header-company"
										type="text"
										bind:value={editableCompany}
										on:input={() => {
											invalidatePdf();
										}}
										class="input"
										disabled={isPdfGenerating}
									/>
								</div>
							</div>

							<div class="grid grid-cols-1 md:grid-cols-2 gap-6">
								<div>
									<label
										for="header-firstname"
										class="block text-[10px] font-bold uppercase tracking-wider text-[#64748B] mb-2"
										>{$_('main.first_name', {
											default: $_('main.first_name', { default: 'First Name' })
										})}</label
									>
									<input
										id="header-firstname"
										type="text"
										bind:value={firstName}
										on:input={() => {
											invalidatePdf();
											updateNameInCoverLetter();
										}}
										class="input"
										disabled={isPdfGenerating}
									/>
								</div>
								<div>
									<label
										for="header-surname"
										class="block text-[10px] font-bold uppercase tracking-wider text-[#64748B] mb-2"
										>{$_('main.family_name', {
											default: $_('main.family_name', { default: 'Family Name' })
										})}</label
									>
									<input
										id="header-surname"
										type="text"
										bind:value={surname}
										on:input={() => {
											invalidatePdf();
											updateNameInCoverLetter();
										}}
										class="input"
										disabled={isPdfGenerating}
									/>
								</div>
							</div>

							<div class="grid grid-cols-1 md:grid-cols-4 gap-6">
								<div class="md:col-span-2">
									<label
										for="header-street"
										class="block text-[10px] font-bold uppercase tracking-wider text-[#64748B] mb-2"
										>{$_('main.street', {
											default: $_('main.street', { default: 'Street Address' })
										})}</label
									>
									<input
										id="header-street"
										type="text"
										bind:value={addressStreet}
										on:input={invalidatePdf}
										class="input"
										disabled={isPdfGenerating}
									/>
								</div>
								<div>
									<label
										for="header-postcode"
										class="block text-[10px] font-bold uppercase tracking-wider text-[#64748B] mb-2"
										>{$_('main.postcode', {
											default: $_('main.postcode', { default: 'Postcode' })
										})}</label
									>
									<input
										id="header-postcode"
										type="text"
										bind:value={addressPostcode}
										on:input={invalidatePdf}
										class="input"
										disabled={isPdfGenerating}
									/>
								</div>
								<div>
									<label
										for="header-city"
										class="block text-[10px] font-bold uppercase tracking-wider text-[#64748B] mb-2"
										>{$_('main.city_country', {
											default: $_('main.city_country', { default: 'City & Country' })
										})}</label
									>
									<div class="flex gap-2">
										<input
											id="header-city"
											type="text"
											bind:value={addressCity}
											on:input={invalidatePdf}
											class="input flex-1"
											placeholder={$_('main.city', {
												default: $_('main.city', { default: 'City' })
											})}
											disabled={isPdfGenerating}
										/>
										<input
											aria-label={$_('main.country', {
												default: $_('main.country', { default: 'Country' })
											})}
											type="text"
											bind:value={addressCountry}
											on:input={invalidatePdf}
											class="input flex-1"
											placeholder={$_('main.country', {
												default: $_('main.country', { default: 'Country' })
											})}
											disabled={isPdfGenerating}
										/>
									</div>
								</div>
							</div>

							<div class="grid grid-cols-1 md:grid-cols-3 gap-6">
								<div>
									<label
										for="header-email"
										class="block text-[10px] font-bold uppercase tracking-wider text-[#64748B] mb-2"
										>{$_('main.email', {
											default: $_('main.email', { default: 'Email Address' })
										})}</label
									>
									<input
										id="header-email"
										type="email"
										bind:value={email}
										on:input={invalidatePdf}
										class="input"
										disabled={isPdfGenerating}
									/>
								</div>
								<div>
									<label
										for="header-phone"
										class="block text-[10px] font-bold uppercase tracking-wider text-[#64748B] mb-2"
										>{$_('main.phone', {
											default: $_('main.phone', { default: 'Phone Number' })
										})}</label
									>
									<input
										id="header-phone"
										type="tel"
										bind:value={phone}
										on:input={invalidatePdf}
										class="input"
										disabled={isPdfGenerating}
									/>
								</div>
							</div>
						</div>
					</details>
				</div>

				<!-- Only possible with a CV. A new job or CV starts a new comparison -->
				{#if contextText}
					{#key `${editableJobDescription}\n${contextText}`}
						<JobMatch
							jobDescription={editableJobDescription || jobData?.description || ''}
							cvText={contextText}
						/>
					{/key}
				{/if}

				<!-- Version Selector -->
				<div
					class="mb-8 p-6 bg-[#F8FAFC] border border-[#E2E8F0] rounded-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4 shadow-sm"
				>
					<div class="space-y-1">
						<span class="text-[10px] font-bold uppercase tracking-wider text-[#64748B]">
							{$_('main.selected_version', { default: 'Selected version' })}
						</span>
						<div class="flex flex-wrap items-baseline gap-2">
							<span class="text-base font-bold text-[#0F172A]">
								{versionNames[currentVersionIndex]}
							</span>
							{#if source}
								<span class="text-xs text-[#64748B]">{source}</span>
							{/if}
						</div>
					</div>

					<div class="flex items-center gap-4">
						{#if isLoadingAlternatives || isGenerating}
							<div
								class="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-sky-50 border border-sky-200 text-xs font-semibold text-[#0369A1]"
							>
								<svg
									class="animate-spin h-3.5 w-3.5 text-[#0369A1]"
									xmlns="http://www.w3.org/2000/svg"
									fill="none"
									viewBox="0 0 24 24"
								>
									<circle
										class="opacity-25"
										cx="12"
										cy="12"
										r="10"
										stroke="currentColor"
										stroke-width="4"
									></circle>
									<path
										class="opacity-75"
										fill="currentColor"
										d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
									></path>
								</svg>
								<span>{$_('main.writing_versions', { default: 'Writing more versions...' })}</span>
							</div>
						{/if}

						{#if allCoverLetters.length > 1}
							<div class="flex flex-col min-w-[200px]">
								<select
									id="version-select"
									aria-label={$_('main.selected_version', { default: 'Selected version' })}
									value={currentVersionIndex}
									on:change={(e) => switchVersion(parseInt(e.currentTarget.value))}
									class="block w-full px-3 py-2 text-sm font-semibold bg-white border border-[#E2E8F0] rounded-lg text-[#475569] hover:border-[#0369A1] focus:outline-none focus:ring-1 focus:ring-[#0369A1] focus:border-[#0369A1] transition-all cursor-pointer"
								>
									{#each allCoverLetters as _version, index}
										<option value={index}>
											{versionNames[index]}
										</option>
									{/each}
								</select>
							</div>
						{/if}
					</div>
				</div>

				<div class="space-y-4 pt-4">
					{#if !pdfUrl}
						<button
							on:click={handleGeneratePdf}
							disabled={isPdfGenerating || !coverLetter.trim()}
							class="btn btn-primary w-full py-5 text-lg flex items-center justify-center gap-3"
						>
							{#if isPdfGenerating}
								<svg
									class="animate-spin h-6 w-6 text-white"
									xmlns="http://www.w3.org/2000/svg"
									fill="none"
									viewBox="0 0 24 24"
								>
									<circle
										class="opacity-25"
										cx="12"
										cy="12"
										r="10"
										stroke="currentColor"
										stroke-width="4"
									></circle>
									<path
										class="opacity-75"
										fill="currentColor"
										d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
									></path>
								</svg>
								{$_('main.preparing_pdf', {
									default: $_('main.preparing_pdf', { default: 'Preparing PDF...' })
								})}
							{:else}
								<svg
									xmlns="http://www.w3.org/2000/svg"
									class="h-6 w-6"
									fill="none"
									viewBox="0 0 24 24"
									stroke="currentColor"
								>
									<path
										stroke-linecap="round"
										stroke-linejoin="round"
										stroke-width="2"
										d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"
									/>
								</svg>
								{$_('main.download_as_pdf', {
									default: $_('main.download_as_pdf', { default: 'Download as PDF' })
								})}
							{/if}
						</button>
					{:else}
						<div
							class="bg-green-50 border border-green-100 rounded-xl p-8 text-center animate-in zoom-in-95 duration-500"
						>
							<div
								class="w-16 h-16 bg-green-100 text-green-600 rounded-full flex items-center justify-center mx-auto mb-4 shadow-sm"
							>
								<svg
									xmlns="http://www.w3.org/2000/svg"
									class="h-8 w-8"
									fill="none"
									viewBox="0 0 24 24"
									stroke="currentColor"
								>
									<path
										stroke-linecap="round"
										stroke-linejoin="round"
										stroke-width="2"
										d="M5 13l4 4L19 7"
									/>
								</svg>
							</div>
							<h3 class="text-xl font-bold text-[#0F172A] mb-2">
								{$_('main.ready', {
									default: $_('main.ready', { default: 'Ready for Submission' })
								})}
							</h3>
							<p class="text-[#334155] text-sm mb-6 max-w-xs mx-auto">
								{$_('main.ready_desc', {
									default: $_('main.ready_desc', {
										default:
											'Your personalized cover letter has been generated and is ready for download.'
									})
								})}
							</p>

							<div class="flex flex-col gap-3">
								<button
									on:click={handleDownload}
									class="btn btn-primary w-full py-4 flex items-center justify-center gap-2"
								>
									<svg
										xmlns="http://www.w3.org/2000/svg"
										class="h-5 w-5"
										fill="none"
										viewBox="0 0 24 24"
										stroke="currentColor"
									>
										<path
											stroke-linecap="round"
											stroke-linejoin="round"
											stroke-width="2"
											d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4"
										/>
									</svg>
									{$_('main.download_pdf', {
										default: $_('main.download_pdf', { default: 'Download PDF' })
									})}
								</button>
								<button
									on:click={startOver}
									class="text-[#64748B] hover:text-[#0F172A] text-sm font-semibold py-2"
								>
									{$_('main.start_over', {
										default: $_('main.start_over', { default: 'Start Over' })
									})}
								</button>
							</div>
						</div>
					{/if}

					{#if !downloaded}
						<button on:click={startOver} class="btn btn-secondary w-full py-4">
							{$_('main.start_over', { default: $_('main.start_over', { default: 'Start Over' }) })}
						</button>
					{/if}
				</div>
			</div>
		{/if}
	</div>
</div>

<style>
	.prose p {
		white-space: pre-wrap;
	}
</style>
