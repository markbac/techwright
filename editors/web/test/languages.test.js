import { test } from "node:test";
import assert from "node:assert/strict";
import { languageFor } from "../src/languages.js";

const named = (path) => {
  const support = languageFor(path);
  return Array.isArray(support) ? null : support.language;
};

test("source files are highlighted by their suffix", () => {
  for (const path of ["src/meter.c", "src/meter.h", "src/app.cpp", "src/app.hpp", "src/main.cc", "tools/tariff.py",
    "app/Main.java", "app/Program.cs", "cmd/main.go", "src/lib.rs", "web/app.ts", "web/App.tsx", "build.gradle",
    "lib/x.kt", "rtl/top.sv", "proto/meter.proto", "scripts/run.ps1", "scripts/run.sh", "app.csproj"]) {
    assert.notEqual(named(path), null, `${path} has a language`);
  }
});

test("files known by their whole name are highlighted too", () => {
  for (const path of ["Makefile", "build/Dockerfile", "CMakeLists.txt", "Jenkinsfile"]) assert.notEqual(named(path), null, path);
});

test("a file of no known language is plain text, not an error", () => {
  assert.equal(named("notes/readme.unknown"), null);
});
