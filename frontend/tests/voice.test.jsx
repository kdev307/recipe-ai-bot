import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../src/App";
import * as api from "../src/api";
import MessageInput from "../src/components/MessageInput";
import RecipeCard from "../src/components/RecipeCard";
import { FakeRecognition } from "./setup";

vi.mock("../src/api", async (original) => ({
  ...(await original()),
  getChats: vi.fn(),
  getChat: vi.fn(),
  getMe: vi.fn(),
  getPreferences: vi.fn(),
}));

const RECIPE = {
  id: -1,
  title: "Dal",
  aiWritten: true,
  ingredients: ["lentils"],
  steps: ["Rinse the lentils. Drain them.", "Boil for 20 minutes.", "Serve."],
};

const button = (name) => screen.getByRole("button", { name });
const box = () => screen.getByRole("textbox", { name: "Message" });
const alert = () => screen.getByRole("alert").textContent;
const mic = () => FakeRecognition.last;
const saying = () => window.speechSynthesis.saying;
const currentStep = () => document.querySelector('[aria-current="step"]')?.textContent;

describe("speaking a message", () => {
  let user, onSend;
  beforeEach(() => {
    user = userEvent.setup();
    onSend = vi.fn();
  });
  const open = () => render(<MessageInput onSend={onSend} disabled={false} />);

  it("puts the words in the box and never sends them itself", async () => {
    open();
    await user.type(box(), "Dinner.");
    await user.click(button("Speak a message"));
    expect(screen.getByRole("status").textContent).toMatch(/Listening/);
    act(() => mic().hear("I'm allergic"));
    expect(box().value).toBe("Dinner. I'm allergic");
    act(() => mic().hear("I'm allergic to peanuts"));
    await user.click(button("Stop listening"));
    expect(mic().stop).toHaveBeenCalled();
    act(() => mic().hear("I'm allergic to", " peanuts and eggs")); // The last words arrive late.
    act(() => mic().onend());
    expect(box().value).toBe("Dinner. I'm allergic to peanuts and eggs");
    expect(screen.getByRole("status").textContent).toMatch(/Check the words/);
    expect(onSend).not.toHaveBeenCalled();
    await user.click(button("Send"));
    expect(onSend).toHaveBeenCalledExactlyOnceWith("Dinner. I'm allergic to peanuts and eggs");
  });

  it("keeps corrections and clears the box after sending", async () => {
    open();
    await user.click(button("Speak a message"));
    act(() => mic().hear("allergic to peas"));
    const recognition = mic();
    await user.type(box(), "{Backspace}nuts");
    act(() => recognition.hear("allergic to peas please"));
    expect(box().value).toBe("allergic to peanuts");
    expect(recognition.abort).toHaveBeenCalled();
    await user.click(button("Speak a message"));
    await user.tab();
    await user.keyboard("{Enter}"); // Send while still listening.
    act(() => mic().hear("late words"));
    expect(onSend).toHaveBeenCalledOnce();
    expect(box().value).toBe("");
  });

  it("is hidden when the browser can't recognise speech", () => {
    delete window.webkitSpeechRecognition;
    open();
    expect(screen.queryByRole("button", { name: "Speak a message" })).toBeNull();
    expect(box()).toBeTruthy();
  });

  it.each([
    ["not-allowed", /Microphone access is blocked/],
    ["service-not-allowed", /Microphone access is blocked/],
    ["audio-capture", /No microphone/],
    ["network", /couldn't be reached/],
    ["no-speech", /didn't hear anything/],
    ["something-new", /didn't work/],
  ])("explains %s and can try again", async (error, message) => {
    open();
    await user.click(button("Speak a message"));
    act(() => mic().fail(error));
    expect(alert()).toMatch(message);
    await user.click(button("Speak a message"));
    expect(screen.queryByRole("alert")).toBeNull();
    expect(FakeRecognition.started).toBe(2);
  });

  it("works by keyboard", async () => {
    open();
    await user.tab();
    await user.tab();
    expect(document.activeElement).toBe(button("Speak a message"));
    await user.keyboard("{Enter}");
    expect(document.activeElement).toBe(button("Stop listening"));
    await user.keyboard(" ");
    expect(mic().stop).toHaveBeenCalled();
  });
});

describe("reading steps aloud", () => {
  let user;
  beforeEach(() => {
    user = userEvent.setup();
  });
  const open = () => render(<RecipeCard recipe={RECIPE} startOpen />);

  it("reads and highlights one step at a time", async () => {
    open();
    await user.click(button("Read steps aloud"));
    expect(saying()).toBe("Step 1. Rinse the lentils. Drain them.");
    expect(currentStep()).toBe(RECIPE.steps[0]);
    await user.click(button("Next"));
    expect(saying()).toBe("Step 2. Boil for 20 minutes.");
    expect(currentStep()).toBe(RECIPE.steps[1]);
    await user.click(button("Repeat"));
    expect(saying()).toBe("Step 2. Boil for 20 minutes.");
    await user.click(button("Previous"));
    expect(currentStep()).toBe(RECIPE.steps[0]);
    await user.click(button("Stop"));
    expect(saying()).toBe("");
    expect(currentStep()).toBeUndefined();
    expect(screen.queryByRole("alert")).toBeNull(); // Stopping isn't a failure.
  });

  it("moves on by itself and finishes after the last step", async () => {
    open();
    await user.click(button("Read steps aloud"));
    vi.useFakeTimers();
    const finishStep = () =>
      act(() => {
        window.speechSynthesis.queue.splice(0).forEach((u) => u.onend?.());
        vi.advanceTimersByTime(1000);
      });
    try {
      finishStep();
      expect(saying()).toBe("Step 2. Boil for 20 minutes.");
      expect(currentStep()).toBe(RECIPE.steps[1]);
      finishStep();
      expect(currentStep()).toBe("Serve.");
      finishStep();
      expect(currentStep()).toBeUndefined();
      expect(button("Read steps aloud")).toBeTruthy();
    } finally {
      vi.useRealTimers();
    }
  });

  it.each([
    ["Stop", ""],
    ["Repeat", "Step 1. Rinse the lentils. Drain them."],
  ])("does not move on after %s is pressed in the pause", async (name, expected) => {
    open();
    await user.click(button("Read steps aloud"));
    window.speechSynthesis.queue.splice(0).forEach((u) => u.onend?.());
    await user.click(button(name));
    await act(() => new Promise((resolve) => setTimeout(resolve, 1100)));
    expect(saying()).toBe(expected);
  });

  it("keeps keyboard focus on the controls", async () => {
    open();
    button("Read steps aloud").focus();
    await user.keyboard("{Enter}");
    expect(document.activeElement).toBe(button("Next"));
    await user.keyboard("{Enter}{Enter}{Enter}"); // The last press has no next step.
    expect(currentStep()).toBe("Serve.");
    expect(document.activeElement).toBe(button("Next"));
    expect(button("Next").getAttribute("aria-disabled")).toBe("true");
    expect(screen.getByRole("group", { name: "Reading Dal" })).toBeTruthy();
    await user.tab();
    await user.keyboard("{Enter}");
    expect(document.activeElement).toBe(button("Read steps aloud"));
  });

  it("stops when the steps are closed, but not when another section is", async () => {
    open();
    await user.click(button("Read steps aloud"));
    const toggle = (title) => {
      const details = screen.getByText(title).closest("details");
      act(() => {
        details.open = false;
        details.dispatchEvent(new Event("toggle"));
      });
    };
    toggle("Ingredients (1)");
    expect(saying()).not.toBe("");
    toggle("Steps (3)");
    expect(saying()).toBe("");
  });

  it("reads one card at a time, and removing another card doesn't stop it", async () => {
    const cards = (ids) => ids.map((id) => <RecipeCard key={id} recipe={RECIPE} startOpen />);
    const { rerender } = render(<>{cards([1, 2, 3])}</>);
    await user.click(screen.getAllByRole("button", { name: "Read steps aloud" })[0]);
    await user.click(screen.getAllByRole("button", { name: "Read steps aloud" })[0]);
    expect(screen.getAllByRole("group", { name: /^Reading/ })).toHaveLength(1);
    rerender(<>{cards([1, 2])}</>);
    expect(saying()).toMatch(/^Step 1/);
    rerender(<>{cards([1])}</>);
    expect(saying()).toBe("");
  });

  it("is hidden when the browser can't speak, and the steps still show", () => {
    delete window.speechSynthesis;
    open();
    expect(screen.queryByRole("button", { name: "Read steps aloud" })).toBeNull();
    expect(screen.getByText("Serve.")).toBeTruthy();
  });

  it("says so when the voice fails", async () => {
    open();
    await user.click(button("Read steps aloud"));
    act(() => window.speechSynthesis.queue[0].onerror({ error: "synthesis-failed" }));
    expect(alert()).toMatch(/couldn't read this aloud/);
    expect(button("Read steps aloud")).toBeTruthy();
  });
});

describe("in the app", () => {
  let user;
  beforeEach(async () => {
    user = userEvent.setup();
    api.getMe.mockResolvedValue({ user: null, sign_in_available: false });
    api.getPreferences.mockResolvedValue({ allergies: [], exclusions: [], diets: [] });
    api.getChats.mockResolvedValue([
      { id: "a", title: "Dal chat" },
      { id: "b", title: "Other chat" },
    ]);
    api.getChat.mockImplementation(async (id) => [
      { user_message: `question ${id}`, bot_response: "reply", recipes: id === "a" ? [RECIPE] : [] },
    ]);
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Read steps aloud" }));
    expect(saying()).toMatch(/^Step 1/);
  });
  const sidebar = () => within(screen.getAllByRole("navigation", { name: "Chats" })[0]);

  it("stops reading when another chat is opened", async () => {
    await user.click(sidebar().getByRole("button", { name: "Other chat" }));
    await screen.findByText("question b");
    expect(saying()).toBe("");
  });

  it("stops reading when a new chat is started", async () => {
    await user.click(sidebar().getByRole("button", { name: "New chat" }));
    await waitFor(() => expect(saying()).toBe(""));
  });

  it("never listens and reads at the same time", async () => {
    await user.click(button("Speak a message"));
    expect(saying()).toBe("");
    expect(button("Stop listening")).toBeTruthy();
    const recognition = mic();
    await user.click(button("Read steps aloud"));
    expect(recognition.abort).toHaveBeenCalled();
    expect(button("Speak a message")).toBeTruthy();
    expect(saying()).toMatch(/^Step 1/);
  });

  it("stops when the page is left", () => {
    act(() => window.dispatchEvent(new Event("pagehide")));
    expect(saying()).toBe("");
  });
});
