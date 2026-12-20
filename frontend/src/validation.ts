export function meaningfulText(value: string): boolean {
  const letters = [...value.toLowerCase()].filter((char) => /\p{L}/u.test(char))
  const compact = letters.join('')
  return letters.length > 0
    && !(letters.length >= 4 && new Set(letters).size === 1)
    && !/^(?:asdfghjkl|qwertyuiop|zxcvbnm|asdf|asd|qwerty|zxcv|hjkl|jkl|qaz|wsx|abc|xyz)+$/.test(compact)
}

export function meaningfulNote(value: string): boolean {
  const note = value.trim().toLowerCase()
  const words = note.match(/\p{L}+/gu) ?? []
  const denseMash = /(?:[a-z]+\d+){3,}[a-z]+/.test(note) && (note.match(/[;|]/g) ?? []).length >= 2
  return meaningfulText(note)
    && !denseMash
    && words.join('').length >= 4
    && !(words.length >= 3 && new Set(words).size === 1)
    && !['hello', 'hi', 'hey', 'test', 'testing', 'nothing', 'n/a', 'lorem ipsum'].includes(note.replace(/[.!? ]+$/, ''))
    && !(words.length === 1 && /^[a-z]{8,}$/.test(words[0]) && !/[aeiouy]/.test(words[0]))
}
