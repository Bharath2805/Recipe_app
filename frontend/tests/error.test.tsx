import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AppError from "../app/error";

vi.mock("next/link", () => ({
  default: ({
    href,
    children,
    ...props
  }: {
    href: string;
    children: React.ReactNode;
    [key: string]: unknown;
  }) => (
    <a href={typeof href === "string" ? href : "#"} {...props}>
      {children}
    </a>
  )
}));

function renderError(reset: () => void = vi.fn()) {
  const error = Object.assign(
    new Error("SENSITIVE: database connection failed at /Users/secret/path"),
    { digest: "digest-abc123" }
  );
  render(<AppError error={error} reset={reset} />);
  return { error, reset };
}

describe("AppError boundary", () => {
  beforeEach(() => {
    // The component logs in non-production; silence it so test output stays clean.
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  it("renders the fallback UI with an accessible level-1 heading", () => {
    renderError();
    expect(
      screen.getByRole("heading", { level: 1, name: /could not be prepared/i })
    ).toBeInTheDocument();
  });

  it("shows a clear, reassuring message", () => {
    renderError();
    expect(screen.getByText(/your saved data was not changed/i)).toBeInTheDocument();
  });

  it("never exposes the raw error message, stack, digest, or file paths", () => {
    renderError();
    const text = document.body.textContent ?? "";
    expect(text).not.toContain("SENSITIVE");
    expect(text).not.toContain("digest-abc123");
    expect(text).not.toContain("/Users/");
    expect(screen.queryByText(/database connection failed/i)).not.toBeInTheDocument();
  });

  it("calls reset when the Try again button is clicked", async () => {
    const reset = vi.fn();
    renderError(reset);
    await userEvent.click(screen.getByRole("button", { name: /try again/i }));
    expect(reset).toHaveBeenCalledTimes(1);
  });

  it("Try again is keyboard-operable and invokes reset", async () => {
    const reset = vi.fn();
    renderError(reset);
    const button = screen.getByRole("button", { name: /try again/i });
    button.focus();
    expect(button).toHaveFocus();
    await userEvent.keyboard("{Enter}");
    expect(reset).toHaveBeenCalled();
  });

  it("offers an accessible route back to the workspace", () => {
    renderError();
    const link = screen.getByRole("link", { name: /return to kitchen/i });
    expect(link).toHaveAttribute("href", "/");
  });
})
