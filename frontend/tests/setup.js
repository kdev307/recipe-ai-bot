import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";

/** Stands in for the browser's microphone. Tests decide what it hears. */
export class FakeRecognition {
  static last = null;
  static started = 0;
  constructor() {
    FakeRecognition.last = this;
  }
  start() {
    FakeRecognition.started += 1;
  }
  stop = vi.fn();
  abort = vi.fn();
  hear(...phrases) {
    this.onresult({ results: phrases.map((transcript) => [{ transcript }]) });
  }
  fail(error) {
    this.onerror({ error });
    this.onend();
  }
}

/** Records what is being said. Like Chrome, cancelling reports an error on each utterance. */
export class FakeSynthesis {
  queue = [];
  speak = (utterance) => this.queue.push(utterance);
  cancel = vi.fn(() => {
    this.queue.splice(0).forEach((u) => u.onerror?.({ error: "interrupted" }));
  });
  get saying() {
    return this.queue.map((u) => u.text).join(" ");
  }
}

beforeEach(() => {
  FakeRecognition.last = null;
  FakeRecognition.started = 0;
  window.webkitSpeechRecognition = FakeRecognition;
  window.speechSynthesis = new FakeSynthesis();
  window.SpeechSynthesisUtterance = class {
    constructor(text) {
      this.text = text;
    }
  };
  // Not in jsdom.
  Element.prototype.scrollIntoView = vi.fn();
  HTMLDialogElement.prototype.close = vi.fn();
});

afterEach(() => {
  cleanup();
  for (const name of [
    "SpeechRecognition",
    "webkitSpeechRecognition",
    "speechSynthesis",
    "SpeechSynthesisUtterance",
  ]) {
    delete window[name];
  }
});
