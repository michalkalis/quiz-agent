// Credit of a sound in a post. CC BY asks for the author, the licence and a note of the change;
// our own, CC0 and public domain sounds need none.
import type {Language} from '../src/types';

export type Rights = {author: string; source_page: string | null; license: string; license_url: string | null; changes: string | null};

const WORDS: Record<Language, {sound: string; edited: string}> = {
	en: {sound: 'Sound', edited: 'edited'},
	sk: {sound: 'Zvuk', edited: 'upravené'},
	cs: {sound: 'Zvuk', edited: 'upraveno'},
};

const needsCredit = (r: Rights) => r.license.startsWith('CC BY');

/** Small print on the answer card. */
export const creditLine = (r: Rights, language: Language): string | null => {
	if (!needsCredit(r)) return null;
	const w = WORDS[language];
	return `${w.sound}: ${r.author}, ${r.license}${r.changes ? `, ${w.edited}` : ''}`;
};

/** The same with the links, for the post's caption. `source`: the source page under an address that does not name the
 * animal (Commons `?curid=`), since the file name would give the answer away. */
export const creditCaption = (r: Rights, language: Language, source = r.source_page): string | null => {
	const line = creditLine(r, language);
	return line && `${line}\n${source}\n${r.license_url}`;
};
