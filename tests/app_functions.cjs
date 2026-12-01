const fs = require('node:fs');
const app = fs.readFileSync('web/app.js', 'utf8');

// Top-level declarations in app.js either fit on one line or close at column zero.
module.exports = function appFunctions(...names) {
 return names.map(name => {
  const start = app.indexOf('\nfunction '+name+'(');
  if (start < 0) throw new Error('Missing app function '+name);
  const firstEnd = app.indexOf('\n', start+1);
  const end = app[firstEnd-1] === '}' ? firstEnd : app.indexOf('\n}', firstEnd)+2;
  return app.slice(start+1, end);
 }).join('\n');
};
