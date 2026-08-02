import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Formula } from "../src/shared/components/Formula";

describe("Formula", () => {
  it("renders the APU equation with an accessible text alternative", () => {
    render(
      <Formula
        expression="C_D=C_E+C_{MO}+C_M+C_T"
        label="Suma del costo directo"
      />,
    );

    expect(screen.getByLabelText("Suma del costo directo")).toBeInTheDocument();
    expect(document.querySelector(".katex")).toBeInTheDocument();
  });
});
