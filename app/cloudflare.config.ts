import {
  bindings,
  defineConfig,
  defineWorker,
  type InferEnv,
  type UnwrapConfig,
} from "cf/config";

export const workerConfig = defineWorker(() => ({
  name: "maiam-so-dong-hanh",
  compatibilityDate: "2026-11-28",
  compatibilityFlags: ["nodejs_compat"],
  entrypoint: "./src/index.ts",
  domains: ["haven.duypham.me"],
  workersDev: false,
  previewUrls: false,
  observability: {
    enabled: true,
    logs: {
      enabled: true,
      headSamplingRate: 1,
    },
    traces: {
      enabled: true,
      headSamplingRate: 0.1,
    },
  },
  assets: {
    notFoundHandling: "none",
    runWorkerFirst: true,
  },
  env: {
    DB: bindings.d1({
      name: "maiam-so-dong-hanh-db",
    }),
    ASSETS: bindings.assets(),
  },
}));

export type WorkerEnv = InferEnv<UnwrapConfig<typeof workerConfig>>;

export default defineConfig({
  accountId: "76cf12a5975b729026f1b1dd89005e53",
  worker: workerConfig,
});
