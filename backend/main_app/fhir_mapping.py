"""Deterministic mappings for PulsePak report Table 5.1."""

import re


def map_draft(content, patient_id, encounter_id):
    patient = {'reference': f'Patient/{patient_id}'}
    encounter = {'reference': f'Encounter/{encounter_id}'}
    links = {'subject': patient, 'encounter': encounter}
    items = []

    def add(section, index, resource=None, *, issue=None, severity='warning'):
        items.append({'section': section, 'index': index, 'resource': resource,
                      'issue': issue, 'severity': severity if issue else None})

    def observation(code, **value):
        return {'resourceType': 'Observation', 'status': 'final', 'code': code, **links, **value}

    for section in ('presenting_complaints', 'symptom_details', 'examination_findings', 'stated_assessments'):
        for index, fact in enumerate(content[section]):
            assertion = fact['assertion']
            if assertion in {'uncertain', 'not_applicable'} or (
                    section == 'stated_assessments' and assertion != 'present'):
                add(section, index, issue='This assertion requires clarification before it can be mapped.')
                continue
            text = fact['value'].strip()
            if not text:
                add(section, index, issue='Enter the reviewed finding.', severity='error')
                continue
            field = fact['field'].strip().lower().replace(' ', '_')
            if section == 'stated_assessments' and field in {'diagnosis', 'clinical_diagnosis', 'problem'}:
                resource = {'resourceType': 'Condition', 'code': {'text': text}, **links}
            else:
                # The reviewed text may already contain negation. Preserve it verbatim
                # as text rather than interpreting it as the name of a positive finding.
                reason = 'Denied' if assertion == 'denied' else 'Present'
                resource = observation({'text': fact['field'].replace('_', ' ')},
                                       valueString=text, interpretation=[{'text': reason}])
            add(section, index, resource)

    for index, item in enumerate(content['measurements']):
        section = 'measurements'
        if item['assertion'] != 'present' or item['source'] == 'uncertain':
            add(section, index, issue='The measurement or its source is uncertain.')
            continue
        name, value, unit = item['name'].strip(), item['value'].strip(), (item['unit'] or '').strip()
        if name.lower() in {'blood pressure', 'bp'}:
            pressure = re.fullmatch(r'([1-9][0-9]{0,2})\s*/\s*([1-9][0-9]{0,2})', value)
            if not pressure or unit.lower() not in {'mmhg', 'mm[hg]'}:
                add(section, index, issue='Enter blood pressure as systolic/diastolic in mmHg.', severity='error')
                continue
            resource = observation({'coding': [{'system': 'http://loinc.org', 'code': '85354-9'}]},
                category=[{'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/observation-category',
                                       'code': 'vital-signs'}]}],
                component=[
                    {'code': {'coding': [{'system': 'http://loinc.org', 'code': code}]},
                     'valueQuantity': {'value': int(number), 'unit': 'mmHg',
                                       'system': 'http://unitsofmeasure.org', 'code': 'mm[Hg]'}}
                    for code, number in zip(('8480-6', '8462-4'), pressure.groups())
                ])
        else:
            # Keep the original precision, scale and ranges without guessing a UCUM code.
            resource = observation({'text': name}, valueString=' '.join(part for part in (value, unit) if part))
        resource['note'] = [{'text': {
            'clinician_stated': 'Clinician stated', 'patient_report': 'Patient reported',
            'chart_mentioned': 'Chart mentioned',
        }[item['source']]}]
        add(section, index, resource)

    for index, medicine in enumerate(content['medications']):
        if medicine['use'] != 'explicit_plan' or medicine['assertion'] != 'present':
            add('medications', index, issue='A reported or uncertain medication does not establish a prescription.')
            continue
        fields = ('name', 'dose', 'unit', 'route', 'frequency', 'duration')
        missing = [field for field in fields if not (medicine[field] or '').strip()]
        if missing and ('name' in missing or 'dose' in missing or 'frequency' in missing):
            add('medications', index, issue='Clarify prescription fields: ' + ', '.join(missing) + '.',
                severity='error')
            continue
        instruction = ' '.join(medicine[field].strip() for field in fields[1:] if medicine[field])
        add('medications', index, {'resourceType': 'MedicationRequest', 'status': 'draft', 'intent': 'order',
            'medicationCodeableConcept': {'text': medicine['name'].strip()}, **links,
            'dosageInstruction': [{'text': instruction}]},
            issue='Clarify optional prescription fields: ' + ', '.join(missing) + '.' if missing else None)

    for index, fact in enumerate(content['instructions_follow_up']):
        if fact['assertion'] == 'present':
            add('instructions_follow_up', index, {'resourceType': 'CarePlan', 'status': 'draft',
                'intent': 'plan', **links, 'description': fact['value']})
        else:
            add('instructions_follow_up', index, issue='Clarify whether the clinician gave this instruction.')

    for section in ('patient_information', 'medical_history', 'surgical_procedure_history', 'allergies', 'investigations'):
        for index, _ in enumerate(content[section]):
            add(section, index, issue='Table 5.1 specifies no mapping for this draft section.')
    return items
