// All Quest wording in one place (English for now; easy to translate later).
// Buddy notes: one is picked at random when a state starts, never the same one twice in a row.
export const NOTES = {
  idle: ['Waiting for homework'],
  setup: ['{name} is getting ready'],
  working: ['{name} is working too', 'Nice and steady', 'Working side by side', 'One row at a time'],
  waiting: ['{name} is waiting for you', '{name} put the pencil down', 'Ready when you are'],
  recovering: ['Pushing the fog away!', "That's it, keep going!", 'Back on track!'],
  paused: ['Break time', '{name} is having a rest too', 'Back in a minute'],
  level: ['Level {n} done — woohoo!', 'Level {n} done!'],
  task: ['On to the next one!', 'Task finished!'],
  session: ['All done tonight!'],
  ended: ['See you next time'],
}

export const REMOTE = {
  on: { title: 'ON TASK', sub: 'Tap if he drifts' },
  off: { title: 'OFF TASK', sub: 'Tap when he is back' },
  paused: { title: 'PAUSED', sub: 'Tap to carry on' },
}
