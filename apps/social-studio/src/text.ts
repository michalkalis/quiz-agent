// Slovak and Czech typesetting for on-screen text: a one-letter word or a number never ends a line, and ď, ľ or ť
// gets a hair of room before the next word (Rethink Sans lets the space collapse: "keď Turci" read as "keďTurci").

/** What goes between `word` and the word after it. */
export const gapAfter = (word: string): string => (/[ďľť]$/u.test(word) ? '\u200a' : '') + (/^["'„“(]?(\p{L}|\d+\.?)$/u.test(word) ? '\u00a0' : ' ');

export const typeset = (text: string): string =>
	text
		.split(' ')
		.map((word, i, all) => (i < all.length - 1 ? word + gapAfter(word) : word))
		.join('');
