import eslint from "@eslint/js";
import prettier from "eslint-config-prettier";
import svelte from "eslint-plugin-svelte";
import globals from "globals";
import ts from "typescript-eslint";

// In flat config a later block that sets a rule replaces the options of every earlier block that set it, so each
// option entry is built once here and spread into every block that sets its rule.
const styleElement = {
    selector: "SvelteStyleElement",
    message: "Components carry classes only; styles live in start.css.",
};
const styleComparison = {
    selector: "BinaryExpression[operator=/^[!=]==?$/] > CallExpression[callee.name='tableStyle']",
    message:
        "What differs between styles lives in the style's look entry under lib/looks/, never in a branch on tableStyle().",
};
// A look draws and never speaks: what a table says aloud goes through the two live regions lib/table/ mounts.
const liveRegionMessage =
    "A look holds no live region; lib/table/Announcement.svelte says what the table says aloud and lib/table/StatusLine.svelte what its line says.";
const liveRegions = [
    { selector: "SvelteAttribute[key.name='aria-live']", message: liveRegionMessage },
    {
        selector: "SvelteAttribute[key.name='role'] > SvelteLiteral[value=/\\b(status|alert|log)\\b/]",
        message: liveRegionMessage,
    },
];
// The import rules below tell a file by its extension, so a specifier into the app's own sources always carries one:
// with none at all, or with a store's `.svelte` alone, it would read like another file. `./$types` is SvelteKit's.
const ownSpecifierWithoutExtension = {
    regex: "^(?:\\.{1,2}/|#lib/|\\$lib/)(?:.*/)?(?!\\$types$)(?:[^./]+|[a-z][^/]*\\.svelte)$",
    caseSensitive: true,
    message: "Write the file's extension (wire.ts, settings.svelte.ts); the import rules tell a file by it.",
};
const signInWords = {
    group: ["**/words.ts", "**/words.js"],
    message: "Sign-in pages read their words from the layout data, never from lib/words.ts.",
    allowTypeImports: true,
};
// The look layer is reached only through its registry and the types of its entry, so a look changes nowhere else.
const lookInternals = ["**/looks/**", "!**/looks/registry.ts", "!**/looks/look.ts"];
const lookMessage =
    "Only lib/looks/registry.ts and the types of lib/looks/look.ts are reached from outside the look layer.";
const lookTypes = { group: ["**/looks/look.ts"], message: lookMessage, allowTypeImports: true };
const outsideLooksBase = [{ group: lookInternals, message: lookMessage }, lookTypes, ownSpecifierWithoutExtension];
// Only lib/table/moments.ts holds a DOM element from anchors.ts; every other caller reads plain boxes through boxAt()
// or presence through markedAt().
const partAtImport = {
    group: ["./anchors.ts", "./anchors.js", "**/table/anchors.ts", "**/table/anchors.js"],
    importNames: ["partAt"],
    message:
        "Only lib/table/moments.ts may import partAt from anchors.ts; read plain boxes through boxAt() or presence through markedAt().",
};
const outsideLooks = [...outsideLooksBase, partAtImport];
// The layout loads the looks' sheets until each entry carries its own.
const layoutOutsideLooks = [
    { group: [...lookInternals, "!**/looks/klassik.css", "!**/looks/strandbar.css"], message: lookMessage },
    lookTypes,
    ownSpecifierWithoutExtension,
    partAtImport,
];
// A look reads the table only through lib/table/, so it never depends on the routes, a store or the wire, not even
// for a type: lib/table/ passes on each type a look draws. It says where its things are by marking them and holds no
// way and no duration of a movement: lib/table/ plays Takt on what a look marks.
const insideLooksMessage =
    "A look reads the table through lib/table/: no routes module, no store outside lib/looks/, no wire.ts.";
const marksOnlyMessage =
    "A look marks its places with marks() of lib/table/anchors.ts and moves nothing: lib/table/ plays Takt on them.";
const insideLooks = [
    { group: ["**/routes/**", "**/wire.ts", "**/wire.js"], message: insideLooksMessage },
    { group: ["**/*.svelte.ts", "!./**", "!#lib/looks/**"], message: insideLooksMessage },
    { group: ["**/takt/**"], message: marksOnlyMessage },
    { group: ["**/table/anchors.ts", "**/table/anchors.js"], allowImportNames: ["marks"], message: marksOnlyMessage },
    ownSpecifierWithoutExtension,
];

export default ts.config(
    { linterOptions: { reportUnusedDisableDirectives: "error" } },
    eslint.configs.recommended,
    ...ts.configs.strictTypeChecked,
    ...svelte.configs.recommended,
    prettier,
    ...svelte.configs.prettier,
    {
        languageOptions: {
            globals: { ...globals.browser, ...globals.node },
            parserOptions: {
                projectService: { allowDefaultProject: ["*.js"] },
                extraFileExtensions: [".svelte"],
            },
        },
    },
    {
        files: ["**/*.svelte", "**/*.svelte.ts"],
        languageOptions: { parserOptions: { parser: ts.parser } },
    },
    {
        files: ["**/*.js"],
        extends: [ts.configs.disableTypeChecked],
    },
    {
        files: ["**/*.svelte"],
        rules: {
            "svelte/no-inline-styles": ["error", { allowTransitions: false }],
            "svelte/no-at-html-tags": "error",
            // A bare `{words[key]}` compiles to a `?? ""` branch no text can take, which the coverage floor counts as
            // unreached; a template string avoids it.
            "@typescript-eslint/no-unnecessary-template-expression": "off",
            "no-restricted-syntax": ["error", styleElement, styleComparison],
        },
    },
    {
        // The error page retries the very address that failed, which no resolve() call can name. Only a navigation
        // resets the boundary of a page that threw while rendering; refreshAll() would leave the error page standing.
        files: ["src/routes/+error.svelte"],
        rules: { "svelte/no-navigation-without-resolve": ["error", { ignoreGoto: true }] },
    },
    {
        files: ["src/**/*.ts"],
        ignores: ["src/lib/looks/**"],
        rules: { "no-restricted-syntax": ["error", styleComparison] },
    },
    {
        // The card back, the scene and the ambience still branch on the style until their parts come from the look
        // entry.
        files: ["src/lib/ui/CardBack.svelte", "src/lib/ui/StyleScene.svelte", "src/lib/ui/Ambience.svelte"],
        rules: { "no-restricted-syntax": ["error", styleElement] },
    },
    {
        // A look branches on its own style.
        files: ["src/lib/looks/**/*.svelte"],
        rules: { "no-restricted-syntax": ["error", styleElement, ...liveRegions] },
    },
    {
        files: ["src/**/*.{ts,js,svelte}"],
        ignores: ["src/lib/looks/**"],
        rules: { "no-restricted-imports": ["error", { patterns: outsideLooks }] },
    },
    {
        files: ["src/lib/table/moments.ts", "src/lib/table/anchors.test.ts"],
        rules: { "no-restricted-imports": ["error", { patterns: outsideLooksBase }] },
    },
    {
        files: ["src/routes/+layout.svelte"],
        rules: { "no-restricted-imports": ["error", { patterns: layoutOutsideLooks }] },
    },
    {
        // A sign-in page is prerendered once per language, so it takes its words from the layout's data; the module's
        // words are those of the language the build runs in.
        files: [
            "src/lib/ui/SignIn.svelte",
            "src/lib/ui/CallSignIn.svelte",
            "src/lib/legal.ts",
            "src/routes/(sign-in)/**",
        ],
        rules: { "no-restricted-imports": ["error", { patterns: [signInWords, ...outsideLooks] }] },
    },
    {
        files: ["src/lib/looks/**"],
        rules: { "no-restricted-imports": ["error", { patterns: insideLooks }] },
    },
    {
        rules: { "@typescript-eslint/no-explicit-any": "error" },
    },
    { ignores: ["build/", ".svelte-kit/", "coverage/", "../src/skat/web/build/"] },
);
