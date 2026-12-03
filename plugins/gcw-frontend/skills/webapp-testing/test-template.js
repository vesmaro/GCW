#!/usr/bin/env node
const file = process.argv[2] || 'default-test';
console.log(`Running sample tests for: ${file}`);
const results = [
  { name: 'login flow', status: 'pass' },
  { name: 'signup flow', status: 'fail', details: 'Submit button missing' }
];
console.log(JSON.stringify(results, null, 2));
process.exit(0);
