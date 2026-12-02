import { useEffect, useRef } from "react";
import { Input } from "../../components/ui/input";
import { Select } from "../../components/ui/select";
import type { ScenarioCatalog } from "./scenario-api";
import type { ScenarioDraftDefinition } from "./scenario-contract";
import type { StartSection } from "./scenario-start-editor";
import { ScenarioCatalogFacets } from "./scenario-catalog-facets";
import { ScenarioCatalogGuideSettings } from "./scenario-catalog-guide-settings";

type Props={focusRequestId?:number;focusField?:"title"|"description"|"service_code"|"category_id";definition:ScenarioDraftDefinition;catalog:ScenarioCatalog;disabled:boolean;existing:boolean;onChange:(value:ScenarioDraftDefinition)=>void;section?:StartSection;onSection?:(section:StartSection)=>void;focusBinding?:boolean;onCategoryDirty?:(dirty:boolean)=>void;onCategoryOpen?:(open:boolean)=>void;onCategoryCreated?:()=>Promise<void>};
export function ScenarioPurpose({definition,catalog,disabled,existing,onChange,section="service",onSection,focusRequestId=0,focusField}:Props){
 const titleRef=useRef<HTMLInputElement>(null),descriptionRef=useRef<HTMLTextAreaElement>(null),serviceRef=useRef<HTMLSelectElement>(null),categoryRef=useRef<HTMLSelectElement>(null),serviceSummary=useRef<HTMLElement>(null),catalogSummary=useRef<HTMLElement>(null);
 useEffect(()=>{if(!focusRequestId)return;const field=focusField==="description"?descriptionRef.current:focusField==="category_id"?categoryRef.current:focusField==="service_code"?serviceRef.current:titleRef.current;const target=field&&!field.disabled?field:section==="catalog"?catalogSummary.current:serviceSummary.current;target?.focus();target?.scrollIntoView?.({block:"nearest"});},[focusRequestId,focusField,section]);
 const categories=catalog.categories.filter(item=>item.service_code===definition.service_code&&item.lifecycle_status!=="archived");
 return <fieldset disabled={disabled} className="space-y-4 min-w-0"><legend className="text-lg font-semibold">Настройки услуги</legend>
  <details open={section==="service"} onToggle={event=>{if(event.currentTarget.open&&section!=="service")onSection?.("service");}}><summary ref={serviceSummary} className="cursor-pointer font-semibold">Услуга и описание</summary><div className="space-y-3 pt-3">
  <label className="block">Название услуги<Input ref={titleRef} maxLength={300} value={definition.title} onChange={event=>onChange({...definition,title:event.target.value})}/></label>
  <label className="block">Описание услуги<textarea ref={descriptionRef} aria-label="Описание услуги" className="field-base w-full min-h-24" maxLength={2000} value={definition.description??""} onChange={event=>onChange({...definition,description:event.target.value})}/></label>
  </div></details>
  <details open={section==="catalog"} onToggle={event=>{if(event.currentTarget.open&&section!=="catalog")onSection?.("catalog");}}><summary ref={catalogSummary} className="cursor-pointer font-semibold">Раздел и категория</summary><div className="space-y-3 pt-3">
  <label className="block">Раздел каталога<Select ref={serviceRef} disabled={existing||!!definition.offering_full_code} value={definition.service_code} onChange={event=>onChange({...definition,service_code:event.target.value,category_id:null})}><option value="">Выберите раздел</option>{catalog.services.filter(item=>item.lifecycle_status!=="retired").map(item=><option key={item.code} value={item.code}>{item.public_title}</option>)}</Select></label>
  <label className="block">Категория (необязательно)<Select ref={categoryRef} disabled={!definition.service_code} value={definition.category_id??""} onChange={event=>{const category_id=event.target.value||null;onChange({...definition,category_id,entry_points:definition.entry_points?.map(entry=>({...entry,category_id:entry.category_id===definition.category_id||!entry.category_id?category_id:entry.category_id}))});}}><option value="">В основном разделе</option>{categories.map(item=><option key={item.id} value={item.id}>{item.title}</option>)}</Select></label>
  <fieldset className="space-y-2 border-t pt-3">
    <legend className="font-medium">Фильтры каталога</legend>
    <p className="text-sm text-slate-500">Метки помогают найти услугу по области и проявлению проблемы. Они действуют для всех входов карты, если у входа нет собственных меток этого фильтра.</p>
    <ScenarioCatalogFacets facets={definition} guide={catalog.catalog_guide} onChange={patch => onChange({ ...definition, ...patch })} />
  </fieldset>
  <div className="border-t pt-3"><ScenarioCatalogGuideSettings definition={definition} onChange={onChange} /></div>
  </div></details>
  <p className="text-sm text-slate-500">Входы из каталога создаются на карте и открывают первый шаг. Название каждого входа видно сотруднику в каталоге.</p>
 </fieldset>;
}
