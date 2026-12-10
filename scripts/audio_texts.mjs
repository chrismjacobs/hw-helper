// stdin: JSON list of sets (as in the bundle) → stdout: { setId: [{ text, kind }] }, the texts each
// set's screens read aloud. Used by `flask audio make` (app/audio.py) so recordings match the app.
import { clipTexts } from '../frontend/src/lib/clips.js'

let input = ''
process.stdin.setEncoding('utf8')
for await (const chunk of process.stdin) input += chunk
const out = {}
for (const set of JSON.parse(input)) out[set.id] = clipTexts(set)
process.stdout.write(JSON.stringify(out))
