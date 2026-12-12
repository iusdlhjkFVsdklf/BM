/* BlockMacro block definitions and toolbox.
 * Block types, field names and input names must match blockmacro/blocks/*.py exactly. */
(function () {
  "use strict";
  const bm = (window.bm = window.bm || {});
  bm.templateNames = [];

  const C = { control: "#e8a33d", mouse: "#4c97ff", keyboard: "#9966ff", image: "#0fa37f", output: "#5b80a5" };
  const BUTTON = ["field_dropdown", "BUTTON", [["left", "left"], ["right", "right"], ["middle", "middle"]]];

  function dd(name, options) {
    return { type: "field_dropdown", name, options };
  }
  function val(name, check) {
    return check ? { type: "input_value", name, check } : { type: "input_value", name };
  }

  // ---- JSON-defined blocks -------------------------------------------------
  const defs = [
    { type: "macro_start", message0: "when Run pressed %1 %2",
      args0: [{ type: "input_dummy" }, { type: "input_statement", name: "DO" }],
      colour: C.control, tooltip: "The macro starts here. Only blocks inside this block run." },
    { type: "macro_forever", message0: "repeat forever %1 %2",
      args0: [{ type: "input_dummy" }, { type: "input_statement", name: "DO" }],
      previousStatement: null, colour: C.control, tooltip: "Repeat until the macro is stopped (or a break block)." },
    { type: "macro_wait", message0: "wait %1 seconds", args0: [val("SECONDS", "Number")],
      previousStatement: null, nextStatement: null, colour: C.control, inputsInline: true },
    { type: "macro_wait_random", message0: "wait random between %1 and %2 seconds",
      args0: [val("MIN", "Number"), val("MAX", "Number")],
      previousStatement: null, nextStatement: null, colour: C.control, inputsInline: true },
    { type: "macro_stop", message0: "stop macro", previousStatement: null, colour: C.control },
    { type: "macro_log", message0: "log %1", args0: [val("TEXT")],
      previousStatement: null, nextStatement: null, colour: C.output, tooltip: "Write a line in the log panel." },

    { type: "mouse_move", message0: "move mouse to x %1 y %2", args0: [val("X", "Number"), val("Y", "Number")],
      previousStatement: null, nextStatement: null, colour: C.mouse, inputsInline: true },
    { type: "mouse_click", message0: "click %1 %2",
      args0: [dd("BUTTON", BUTTON[2]), dd("COUNT", [["single", "1"], ["double", "2"]])],
      previousStatement: null, nextStatement: null, colour: C.mouse, tooltip: "Click where the mouse is." },
    { type: "mouse_click_at", message0: "click %1 %2 at x %3 y %4",
      args0: [dd("BUTTON", BUTTON[2]), dd("COUNT", [["single", "1"], ["double", "2"]]), val("X", "Number"), val("Y", "Number")],
      previousStatement: null, nextStatement: null, colour: C.mouse, inputsInline: true },
    { type: "mouse_button", message0: "mouse %1 button %2",
      args0: [dd("BUTTON", BUTTON[2]), dd("ACTION", [["down", "down"], ["up", "up"]])],
      previousStatement: null, nextStatement: null, colour: C.mouse },
    { type: "mouse_drag", message0: "drag from x %1 y %2 to x %3 y %4",
      args0: [val("X1", "Number"), val("Y1", "Number"), val("X2", "Number"), val("Y2", "Number")],
      previousStatement: null, nextStatement: null, colour: C.mouse, inputsInline: true },
    { type: "mouse_scroll", message0: "scroll %1 clicks", args0: [val("CLICKS", "Number")],
      previousStatement: null, nextStatement: null, colour: C.mouse, inputsInline: true,
      tooltip: "Positive scrolls up, negative scrolls down." },
    { type: "mouse_x", message0: "mouse x", output: "Number", colour: C.mouse },
    { type: "mouse_y", message0: "mouse y", output: "Number", colour: C.mouse },

    { type: "key_press", message0: "press key %1", args0: [{ type: "field_input", name: "KEY", text: "enter" }],
      previousStatement: null, nextStatement: null, colour: C.keyboard,
      tooltip: "Key names: a-z, 0-9, f1-f12, enter, space, tab, esc, backspace, delete, up, down, left, right, shift, ctrl, alt..." },
    { type: "key_hold", message0: "key %1 %2",
      args0: [{ type: "field_input", name: "KEY", text: "w" }, dd("ACTION", [["down (hold)", "down"], ["up (release)", "up"]])],
      previousStatement: null, nextStatement: null, colour: C.keyboard },
    { type: "key_combo", message0: "press combo %1", args0: [{ type: "field_input", name: "COMBO", text: "ctrl+c" }],
      previousStatement: null, nextStatement: null, colour: C.keyboard,
      tooltip: "Keys joined with +. Unreliable in Background mode." },
    { type: "key_type", message0: "type text %1", args0: [val("TEXT")],
      previousStatement: null, nextStatement: null, colour: C.keyboard },

    { type: "match_x", message0: "last match x", output: "Number", colour: C.image },
    { type: "match_y", message0: "last match y", output: "Number", colour: C.image },
  ];
  Blockly.defineBlocksWithJsonArray(defs);

  // ---- Template dropdown that keeps unknown (deleted) template names ------------
  function templateOptions(current) {
    const opts = bm.templateNames.map((n) => [n, n]);
    if (current && !bm.templateNames.includes(current)) opts.push([current + " (missing)", current]);
    if (!opts.length) opts.push(["(no templates)", ""]);
    return opts;
  }

  class TemplateField extends Blockly.FieldDropdown {
    constructor() {
      let self = null;
      super(function () {
        return templateOptions(self ? self.getValue() : null);
      });
      self = this;
    }
    doClassValidation_(value) {
      return typeof value === "string" ? value : null;
    }
    // Never reuse cached options: the list depends on the current value and on bm.templateNames.
    getOptions() {
      return super.getOptions(false);
    }
  }
  bm.TemplateField = TemplateField;

  // ---- Image blocks (JS-defined: dynamic template dropdown) -------------------
  function imageCommon(block, label) {
    block.appendDummyInput("HEAD").appendField(label).appendField(new TemplateField(), "TEMPLATE");
  }
  function imageOptions(block) {
    block.appendDummyInput("OPTS")
      .appendField("confidence").appendField(new Blockly.FieldNumber(0.85, 0.5, 0.99, 0.01), "CONFIDENCE")
      .appendField("match colors").appendField(new Blockly.FieldCheckbox("FALSE"), "COLOR");
    block.appendDummyInput("REGION")
      .appendField("search area x").appendField(new Blockly.FieldNumber(0, 0), "RX")
      .appendField("y").appendField(new Blockly.FieldNumber(0, 0), "RY")
      .appendField("w").appendField(new Blockly.FieldNumber(0, 0), "RW")
      .appendField("h").appendField(new Blockly.FieldNumber(0, 0), "RH")
      .appendField("(w 0 = whole window)");
  }

  Blockly.Blocks["image_found"] = {
    init() {
      imageCommon(this, "image");
      this.appendDummyInput().appendField("is on screen?");
      imageOptions(this);
      this.setOutput(true, "Boolean");
      this.setColour(C.image);
      this.setTooltip("True if the template image is in the target window right now.");
    },
  };
  Blockly.Blocks["image_appears"] = {
    init() {
      imageCommon(this, "image");
      this.appendValueInput("SECONDS").setCheck("Number").appendField("appears within");
      this.appendDummyInput().appendField("seconds?");
      imageOptions(this);
      this.setInputsInline(false);
      this.setOutput(true, "Boolean");
      this.setColour(C.image);
    },
  };
  Blockly.Blocks["image_wait"] = {
    init() {
      imageCommon(this, "wait until image");
      this.appendValueInput("TIMEOUT").setCheck("Number").appendField("appears, timeout");
      this.appendDummyInput().appendField("seconds, then")
        .appendField(new Blockly.FieldDropdown([["continue", "continue"], ["stop macro", "stop"]]), "ON_TIMEOUT");
      imageOptions(this);
      this.setPreviousStatement(true);
      this.setNextStatement(true);
      this.setColour(C.image);
    },
  };
  Blockly.Blocks["image_click"] = {
    init() {
      imageCommon(this, "click on image");
      this.appendDummyInput().appendField("with")
        .appendField(new Blockly.FieldDropdown(BUTTON[2]), "BUTTON")
        .appendField("offset x").appendField(new Blockly.FieldNumber(0), "OFFSET_X")
        .appendField("y").appendField(new Blockly.FieldNumber(0), "OFFSET_Y")
        .appendField("if not found")
        .appendField(new Blockly.FieldDropdown([["skip", "skip"], ["stop macro", "stop"]]), "ON_MISSING");
      imageOptions(this);
      this.setPreviousStatement(true);
      this.setNextStatement(true);
      this.setColour(C.image);
    },
  };

  // break/continue are allowed inside our own forever loop
  try {
    Blockly.libraryBlocks.loops.loopTypes.add("macro_forever");
  } catch (e) {
    console.warn("Could not register macro_forever as a loop type", e);
  }

  // ---- Toolbox ----------------------------------------------------------------
  const N = (n) => ({ shadow: { type: "math_number", fields: { NUM: n } } });
  const T = (t) => ({ shadow: { type: "text", fields: { TEXT: t } } });
  const B = (type, inputs, extra) => Object.assign({ kind: "block", type }, inputs ? { inputs } : {}, extra || {});

  bm.toolbox = {
    kind: "categoryToolbox",
    contents: [
      { kind: "category", name: "Control", colour: C.control, contents: [
        B("macro_start"),
        B("controls_repeat_ext", { TIMES: N(10) }),
        B("macro_forever"),
        B("controls_whileUntil"),
        B("controls_if"),
        B("controls_if", null, { extraState: { hasElse: true } }),
        B("controls_flow_statements"),
        B("macro_wait", { SECONDS: N(1) }),
        B("macro_wait_random", { MIN: N(0.5), MAX: N(1.5) }),
        B("macro_stop"),
        B("macro_log", { TEXT: T("hello") }),
      ] },
      { kind: "category", name: "Logic", categorystyle: "logic_category", contents: [
        B("logic_compare"), B("logic_operation"), B("logic_negate"), B("logic_boolean"),
      ] },
      { kind: "category", name: "Math", categorystyle: "math_category", contents: [
        B("math_number"),
        B("math_arithmetic", { A: N(1), B: N(1) }),
        B("math_random_int", { FROM: N(1), TO: N(100) }),
      ] },
      { kind: "category", name: "Text", categorystyle: "text_category", contents: [
        B("text"), B("text_join"),
      ] },
      { kind: "category", name: "Variables", categorystyle: "variable_category", custom: "VARIABLE" },
      { kind: "category", name: "Mouse", colour: C.mouse, contents: [
        B("mouse_move", { X: N(0), Y: N(0) }),
        B("mouse_click"),
        B("mouse_click_at", { X: N(0), Y: N(0) }),
        B("mouse_button"),
        B("mouse_drag", { X1: N(0), Y1: N(0), X2: N(100), Y2: N(0) }),
        B("mouse_scroll", { CLICKS: N(-3) }),
        B("mouse_x"), B("mouse_y"),
      ] },
      { kind: "category", name: "Keyboard", colour: C.keyboard, contents: [
        B("key_press"), B("key_hold"), B("key_combo"), B("key_type", { TEXT: T("hello") }),
      ] },
      { kind: "category", name: "Image", colour: C.image, contents: [
        B("image_found"),
        B("image_appears", { SECONDS: N(5) }),
        B("image_wait", { TIMEOUT: N(10) }),
        B("image_click"),
        B("match_x"), B("match_y"),
      ] },
    ],
  };
})();
