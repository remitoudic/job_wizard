export type ConnectionState = 'connected' | 'reconnecting' | 'lost';

/** How long the browser may try to reconnect before the user is told. */
export const LOST_AFTER_MS = 30_000;
const RETRY_MS = 3_000;
const CLOSED = 2; // EventSource.CLOSED

/**
 * Listen to the events of a job. Short drops recover on their own, because the server
 * replays the latest status. Returns a function that stops listening.
 */
export function watchJob(
	url: string,
	onEvent: (data: any) => void,
	onState: (state: ConnectionState) => void
): () => void {
	let source: EventSource;
	let lostTimer: ReturnType<typeof setTimeout> | undefined;
	let retryTimer: ReturnType<typeof setTimeout> | undefined;

	function stop() {
		clearTimeout(lostTimer);
		clearTimeout(retryTimer);
		source.onopen = source.onmessage = source.onerror = null;
		source.close();
	}

	function isAlive() {
		if (lostTimer === undefined) return;
		clearTimeout(lostTimer);
		lostTimer = undefined;
		onState('connected');
	}

	function connect() {
		retryTimer = undefined;
		source = new EventSource(url);
		source.onopen = isAlive;
		source.onmessage = (event) => {
			isAlive();
			onEvent(JSON.parse(event.data));
		};
		source.onerror = () => {
			if (lostTimer === undefined) {
				lostTimer = setTimeout(() => {
					stop();
					onState('lost');
				}, LOST_AFTER_MS);
				onState('reconnecting');
			}
			// After an HTTP error the browser gives up, so connect again ourselves
			if (source.readyState === CLOSED && retryTimer === undefined) {
				retryTimer = setTimeout(connect, RETRY_MS);
			}
		};
	}

	connect();
	return stop;
}
