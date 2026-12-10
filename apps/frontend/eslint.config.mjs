import nextCoreWebVitals from "eslint-config-next/core-web-vitals";
import nextTypeScript from "eslint-config-next/typescript";

// eslint-config-next 16 ships native flat configs, so no FlatCompat shim.
const config = [
  ...nextCoreWebVitals,
  ...nextTypeScript,
  {
    ignores: [".next/**", "node_modules/**", "next-env.d.ts", "out/**"],
  },
  {
    rules: {
      "@typescript-eslint/no-unused-vars": [
        "error",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_" },
      ],
      // The dashboard loads auth state and API resources in effects (there is no
      // data-fetching library). That legitimately sets loading state inside an
      // effect, so this React Compiler rule is a warning, not an error. Revisit
      // if the app adopts a cache/SWR layer.
      "react-hooks/set-state-in-effect": "warn",
    },
  },
];

export default config;
