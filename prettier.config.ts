import taiga from '@taiga-ui/prettier-config';

export default {
    ...taiga,
    proseWrap: 'preserve',
    overrides: [
        ...taiga.overrides,
        // Skill descriptions must stay double-quoted for the pack validator.
        {files: 'SKILL.md', options: {singleQuote: false}},
    ],
};
