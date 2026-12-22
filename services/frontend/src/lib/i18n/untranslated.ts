import { parse } from 'svelte/compiler';

const TEXT_ATTRIBUTES = ['placeholder', 'title', 'aria-label', 'alt', 'label'];

/** List the texts in a component's markup that do not come from the translation files. */
export function findUntranslated(source: string): string[] {
	const found: string[] = [];
	const add = (text: string) => {
		const clean = text.replace(/\s+/g, ' ').trim();
		if (/\p{L}{2,}/u.test(clean)) found.push(clean);
	};

	/** Text literals that an expression can show, without the arguments of calls. */
	const addLiterals = (node: any) => {
		if (!node) return;
		if (node.type === 'Literal' && typeof node.value === 'string') add(node.value);
		if (node.type === 'TemplateLiteral') {
			node.quasis.forEach((part: any) => add(part.value.cooked));
			node.expressions.forEach(addLiterals);
		}
		if (node.type === 'ConditionalExpression')
			[node.consequent, node.alternate].forEach(addLiterals);
		if (
			node.type === 'LogicalExpression' ||
			(node.type === 'BinaryExpression' && node.operator === '+')
		)
			[node.left, node.right].forEach(addLiterals);
	};

	const visit = (node: any) => {
		if (!node || node.type === 'Style' || node.type === 'Script') return;
		if (node.type === 'Text') add(node.data);
		if (node.type === 'MustacheTag') addLiterals(node.expression);
		for (const attribute of node.attributes ?? []) {
			if (!TEXT_ATTRIBUTES.includes(attribute.name) || !Array.isArray(attribute.value)) continue;
			attribute.value.forEach(visit);
		}
		for (const key of ['children', 'else', 'pending', 'then', 'catch']) {
			const child = node[key];
			(Array.isArray(child) ? child : [child]).forEach(visit);
		}
	};
	// The parser only reads JavaScript, and the markup is all we need
	const markup = source.replace(/<script[\s\S]*?<\/script>/g, '');
	visit((parse(markup) as any).html);
	return found;
}
