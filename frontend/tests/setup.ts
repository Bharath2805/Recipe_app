import "@testing-library/jest-dom/vitest";
import { configure } from "@testing-library/react";

// Async queries default to a 1 s deadline, which flakes on slow or heavily
// loaded machines; the tests assert states that settle within a few UI polls.
configure({ asyncUtilTimeout: 15_000 });
