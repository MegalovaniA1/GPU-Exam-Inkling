// Inserted in the existing scan panel's closure. Invalidate obsolete asynchronous reads.
function changedScan(){
 if($('scanPreview').hidden)return;
 ticket++;$('scanAgain').disabled=false;
 $('scanEdit').hidden=true;
 window.CudaScan?.clear();
 status('选区或识别方式已变更，请点重新识别。');
}
$('scanKind').addEventListener('change',changedScan);
for(const id of ['scanTurn','scanAll'])$(id).addEventListener('click',changedScan);
canvas.addEventListener('pointerdown',e=>{if(e.button===0)changedScan()});
document.addEventListener('cuda-scan-mode',changedScan);
