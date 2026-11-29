import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';

const packages = new Map([
  ['current', '@flagsmith/nodejs'],
  ['8.1.0', 'flagsmith-before'],
  ['8.1.1', 'flagsmith-after'],
]);
let snapshot;
try {
  const sdkPackage = packages.get(process.argv[2] ?? 'current');
  if (!sdkPackage) throw new TypeError('Unknown SDK slot');
  const { Flagsmith, LocalFileHandler } = await import(sdkPackage);
  const { path, feature, identity, traits } = JSON.parse(readFileSync(0, 'utf8'));
  snapshot = createHash('sha256').update(readFileSync(path)).digest('hex');
  const sdk = new Flagsmith({ offlineMode: true, offlineHandler: new LocalFileHandler(path) });
  const flags = await sdk.getIdentityFlags(identity, traits);
  const flag = flags.allFlags().find(item => item.featureName === feature);
  process.stdout.write(JSON.stringify({ snapshot, result: flag ? {
    found: true, enabled: flag.enabled, valuePresent: flag.value !== undefined,
    value: flag.value, variant: flag.variant ?? null,
  } : { found: false } }));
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
