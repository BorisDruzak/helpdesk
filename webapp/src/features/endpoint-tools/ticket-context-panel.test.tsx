import {render,screen} from "@testing-library/react";
import {expect,it} from "vitest";
import {TicketContextPanel} from "./ticket-context-panel";
it("keeps ticket context focused on the requester, device and agent",()=>{
  const view=render(<TicketContextPanel requester={<p>Заявитель</p>} device={<p>Компьютер</p>} agent={<p>Агент</p>}/>);
  expect(Array.from(view.container.querySelectorAll("[data-context-layer]")).map(n=>n.getAttribute("data-context-layer"))).toEqual(["requester","device","agent"]);
  expect(screen.queryByText(/Observer/)).not.toBeInTheDocument();
});
