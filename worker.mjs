import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { pathToFileURL } from 'node:url';

const packages = new Map([
  ['current', '@flagsmith/nodejs'],
  ['8.1.0', 'flagsmith-before'],
  ['8.1.1', 'flagsmith-after'],
]);

function describe(flag) {
  return flag ? {
    found: true, enabled: flag.enabled, valuePresent: flag.value !== undefined,
    value: flag.value, variant: flag.variant ?? null,
  } : { found: false };
}

let snapshot;
try {
  // 'release' loads an SDK release HYDRA installed into its cache (argv[3] is the generated loader).
  const release = process.argv[2] === 'release' && /[\\/]hydra-load\.mjs$/.test(process.argv[3] ?? '');
  const sdkPackage = release ? pathToFileURL(process.argv[3]).href : packages.get(process.argv[2] ?? 'current');
  if (!sdkPackage) throw new TypeError('Unknown SDK slot');
  const { Flagsmith, LocalFileHandler } = await import(sdkPackage);
  const { path, feature, identity, traits, identities } = JSON.parse(readFileSync(0, 'utf8'));
  snapshot = createHash('sha256').update(readFileSync(path)).digest('hex');
  const sdk = new Flagsmith({ offlineMode: true, offlineHandler: new LocalFileHandler(path) });
  if (Array.isArray(identities)) {
    // Cohort mode: one process evaluates every identity against the same frozen document.
    const results = [];
    for (const entry of identities) {
      const identifier = typeof entry === 'string' ? entry : entry.identifier;
      const flags = await sdk.getIdentityFlags(identifier, typeof entry === 'string' ? (traits ?? {}) : (entry.traits ?? {}));
      results.push(describe(flags.allFlags().find(item => item.featureName === feature)));
    }
    process.stdout.write(JSON.stringify({ snapshot, results }));
  } else {
    const flags = await sdk.getIdentityFlags(identity, traits);
    process.stdout.write(JSON.stringify({ snapshot, result: describe(flags.allFlags().find(item => item.featureName === feature)) }));
  }
} catch (error) {
  let cause = error;
  let kind;
  for (let depth = 0; cause && depth < 6; depth++) {
    if (cause instanceof TypeError && cause.message === 'Do not know how to serialize a BigInt') {
      kind = 'BIGINT_SERIALIZATION';
      break;
    }
    cause = cause.cause;
  }
  process.stdout.write(JSON.stringify({ error: error.name, kind, snapshot }));
  process.exitCode = 2;
}
