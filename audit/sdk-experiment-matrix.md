### HYDRA SDK × experiment compatibility matrix

Feature `hydra_generator_strategy` · reference `python` · 400 identities per release · same frozen environment document for every release

| SDK release | Verdict | Identities moved | Values served | Variant keys |
| --- | --- | --- | --- | --- |
| `node@5.0.0` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `node@5.0.1` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `node@5.1.0` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `node@5.1.1` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `node@6.0.0` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `node@6.0.1` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `node@6.1.0` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `node@6.2.0` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `node@7.0.2` | ❌ reassigns users | 185 | "uniform" 400 | none 400 |
| `node@7.0.3` | ❌ reassigns users | 185 | "uniform" 400 | none 400 |
| `node@8.0.0` | ❌ reassigns users | 185 | "uniform" 400 | none 400 |
| `node@8.0.1` | ❌ reassigns users | 185 | "uniform" 400 | none 400 |
| `node@8.0.2` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `node@8.1.0` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `node@8.1.1` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `node@8.1.2` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `node@9.0.0` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `node@9.0.1` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `node@9.0.2` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `node@9.0.3` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `node@9.1.0` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `node@9.2.0` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `node@9.3.0` | ✅ safe | 0 | "boundary-biased" 185 · "uniform" 215 | boundary_biased 185 · control 215 |
| `node@9.4.0` | ✅ safe | 0 | "boundary-biased" 185 · "uniform" 215 | boundary_biased 185 · control 215 |
| `node@9.5.0` | ✅ safe | 0 | "boundary-biased" 185 · "uniform" 215 | boundary_biased 185 · control 215 |
| `python@3.0.0` | not runnable here | — | release_has_no_offline_mode | — |
| `python@3.0.1` | not runnable here | — | release_has_no_offline_mode | — |
| `python@3.1.0` | not runnable here | — | worker_exit | — |
| `python@3.2.0` | not runnable here | — | worker_exit | — |
| `python@3.2.1` | not runnable here | — | worker_exit | — |
| `python@3.2.2` | not runnable here | — | worker_exit | — |
| `python@3.3.0` | not runnable here | — | release_has_no_offline_mode | — |
| `python@3.4.0` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `python@3.5.0` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `python@3.6.0` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `python@3.7.0` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `python@3.8.0` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `python@3.9.0` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `python@3.9.1` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `python@3.9.2` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `python@3.10.0` | ❌ reassigns users | 185 | "uniform" 400 | none 400 |
| `python@3.10.1` | ❌ reassigns users | 185 | "uniform" 400 | none 400 |
| `python@4.0.0` | 💥 crashes | — | KeyError | — |
| `python@4.0.1` | ❌ reassigns users | 185 | "uniform" 400 | none 400 |
| `python@5.0.0` | 💥 crashes | — | TypeError | — |
| `python@5.0.1` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `python@5.0.2` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `python@5.0.3` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `python@5.1.0` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `python@5.1.1` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `python@5.2.0` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `python@5.3.0` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `python@5.3.1` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `python@5.4.0` | ⚠️ no variant keys | 0 | "boundary-biased" 185 · "uniform" 215 | none 400 |
| `python@5.5.0` | ✅ safe | 0 | "boundary-biased" 185 · "uniform" 215 | boundary_biased 185 · control 215 |
| `python@6.0.0` | ✅ safe | 0 | "boundary-biased" 185 · "uniform" 215 | boundary_biased 185 · control 215 |
| `python@6.1.0` | ✅ safe | 0 | "boundary-biased" 185 · "uniform" 215 | boundary_biased 185 · control 215 |
| `python@6.2.0` | ✅ safe | 0 | "boundary-biased" 185 · "uniform" 215 | boundary_biased 185 · control 215 |
| `python@6.2.1` | ✅ safe | 0 | "boundary-biased" 185 · "uniform" 215 | boundary_biased 185 · control 215 |
| `python@6.2.2` | ✅ safe | 0 | "boundary-biased" 185 · "uniform" 215 | boundary_biased 185 · control 215 |
| `python@6.2.3` | ✅ safe | 0 | "boundary-biased" 185 · "uniform" 215 | boundary_biased 185 · control 215 |
| `python@6.3.0` | ✅ safe | 0 | "boundary-biased" 185 · "uniform" 215 | boundary_biased 185 · control 215 |
| `python@6.5.0` | ✅ safe | 0 | "boundary-biased" 185 · "uniform" 215 | boundary_biased 185 · control 215 |
| `python@6.5.1` | ✅ safe | 0 | "boundary-biased" 185 · "uniform" 215 | boundary_biased 185 · control 215 |
| `python@6.6.0` | ✅ safe | 0 | "boundary-biased" 185 · "uniform" 215 | boundary_biased 185 · control 215 |
| `python@6.7.0` | reference | 0 | — | — |
