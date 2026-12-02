import { fireEvent, render, screen } from "@testing-library/react";
import { expect,it,vi } from "vitest";
import { ScenarioPurpose } from "./scenario-purpose";
import type { ScenarioCatalog } from "./scenario-api";
import type { ScenarioDraftDefinition } from "./scenario-contract";
const catalog={services:[{code:"it",public_title:"ИТ",lifecycle_status:"published",visibility:"public"}],categories:[{id:"a",service_code:"it",title:"Первая"},{id:"b",service_code:"it",title:"Вторая"}],offerings:[],scenarios:[]} as unknown as ScenarioCatalog;
const definition:ScenarioDraftDefinition={schema_version:2,scenario_key:"s",title:"Услуга",service_code:"it",offering_full_code:"it.service",category_id:"a",process_binding:{request_template_key:"internal"},entry_points:[{key:"main",title:"Вход",target_block_id:"q",category_id:"a"},{key:"override",title:"Старый вход",target_block_id:"q",category_id:"old"}]};
it("inherits category changes without silently moving a historical entrance override",()=>{
 const change=vi.fn();render(<ScenarioPurpose definition={definition} catalog={catalog} disabled={false} existing onChange={change}/>);
 fireEvent.change(screen.getByLabelText("Категория (необязательно)"),{target:{value:"b"}});
 expect(change.mock.calls[0][0].entry_points.map((entry:{category_id:string})=>entry.category_id)).toEqual(["b","old"]);
 expect(change.mock.calls[0][0].title).toBe("Услуга");
});
it("shows service placement without internal template and initial-block selectors",()=>{
 render(<ScenarioPurpose definition={definition} catalog={catalog} disabled={false} existing onChange={vi.fn()}/>);
 expect(screen.getByLabelText("Раздел каталога")).toBeDisabled();
 expect(screen.queryByLabelText("Тип обращения")).not.toBeInTheDocument();
 expect(screen.queryByLabelText("Начальный блок")).not.toBeInTheDocument();
 expect(screen.queryByText(/internal/)).not.toBeInTheDocument();
});

it("saves a catalog area for the entire service in the scenario draft", () => {
  const change = vi.fn();
  render(<ScenarioPurpose definition={definition} catalog={catalog} disabled={false} existing section="catalog" onChange={change} />);
  fireEvent.change(screen.getByLabelText("Область проблемы"), { target: { value: "print_scan" } });
  expect(change).toHaveBeenCalledWith({ ...definition, catalog_areas: ["print_scan"] });
});

it("assigns the guide to a public questionnaire and adds missing questions to its first form", () => {
  const change = vi.fn();
  const page = { id: "q", kind: "form_page" as const, title: "Уточнение", fields: [{ key: "existing", type: "text" as const, label: "Существующий вопрос" }] };
  const current = {
    ...definition,
    blocks: [page],
    entry_points: [definition.entry_points![0], { ...definition.entry_points![1], visibility: "internal" as const }],
  };
  const view = render(<ScenarioPurpose definition={current} catalog={catalog} disabled={false} existing section="catalog" onChange={change} />);
  const selector = screen.getByLabelText("Вход в схему «Не знаю, в чём проблема»");
  expect(screen.queryByRole("option", { name: "Старый вход" })).not.toBeInTheDocument();
  fireEvent.change(selector, { target: { value: "main" } });
  expect(change).toHaveBeenLastCalledWith({ ...current, catalog_guide_entry_key: "main" });
  view.rerender(<ScenarioPurpose definition={{ ...current, catalog_guide_entry_key: "main" }} catalog={catalog} disabled={false} existing section="catalog" onChange={change} />);
  fireEvent.click(screen.getByRole("button", { name: "Добавить вопросы для подбора" }));
  expect(change.mock.lastCall?.[0].blocks[0].fields).toEqual([
    page.fields[0],
    expect.objectContaining({ key: "catalog_area", type: "radio", options: expect.arrayContaining([expect.objectContaining({ value: "print_scan" })]) }),
    expect.objectContaining({ key: "catalog_symptom", type: "radio", options: expect.arrayContaining([expect.objectContaining({ value: "unknown" })]) }),
    expect.objectContaining({ key: "problem_details", type: "textarea" }),
  ]);
});
